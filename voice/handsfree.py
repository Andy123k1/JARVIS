"""Use the saved JARVIS preset through Open WebUI from the desktop microphone."""

import argparse
import asyncio
import io
import json
import re
import signal
import ssl
import subprocess
import wave
from collections import deque
from contextlib import asynccontextmanager, contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path
from time import monotonic, sleep, time
from uuid import uuid4

import aiohttp
import numpy as np
import soundfile
import webrtcvad

from wake import FRAME_SAMPLES, SAMPLE_RATE, build_detector


WEBUI = "https://ai.home"
PRESET = "jarvis"
WAKE_LEAD = re.compile(r"^\s*(?:hey\s*[, ]\s*)?j[ae]rvis\b[\s,.!?;:–—-]*", re.I)
ABBREVIATION_END = re.compile(r"\b(?:Mr|Mrs|Ms|Dr|Prof|St|e\.g|i\.e)\.$", re.I)
FRAME_BYTES = SAMPLE_RATE * 20 // 1000 * 2
FOLLOWUP_SECONDS = 5
END_OF_SPEECH_FRAMES = 45
DEFAULT_SPEECH_SPEED = 1.15
CHAT_PARAMS = {
    "temperature", "top_p", "top_k", "min_p", "repeat_penalty", "repeat_last_n", "seed",
    "num_ctx", "num_predict", "max_tokens", "frequency_penalty", "presence_penalty", "think",
    "reasoning_effort", "model_controls",
}
MIC = "jarvis_handsfree_mic"
SINK = "jarvis_handsfree_speaker"


def note(message):
    print(message, flush=True)


def pulse(*args):
    return subprocess.run(["pactl", *args], capture_output=True, check=True, text=True, timeout=6).stdout.strip()


@contextmanager
def audio_devices(config):
    # Remove this service's own orphaned echo module after an unclean exit.
    for line in pulse("list", "short", "modules").splitlines():
        fields = line.split("\t")
        if len(fields) > 2 and fields[1] == "module-echo-cancel" and f"source_name={MIC}" in fields[2].split():
            pulse("unload-module", fields[0])

    source = config.get("source") or pulse("get-default-source")
    sink = config.get("sink") or pulse("get-default-sink")
    if not source or source.endswith(".monitor") or not sink:
        raise RuntimeError("Select a microphone and a playback device in CachyOS audio settings.")
    if config.get("headphones", False):
        yield source, sink
        return

    try:
        module = pulse(
            "load-module", "module-echo-cancel", f"source_master={source}", f"sink_master={sink}",
            f"source_name={MIC}", f"sink_name={SINK}", "aec_method=webrtc",
            "source_properties=priority.session=0", "sink_properties=priority.session=0",
        )
    except subprocess.CalledProcessError as error:
        raise RuntimeError("PipeWire could not start echo cancellation for JARVIS.") from error
    try:
        for _ in range(20):
            fields = [line.split() for line in pulse("list", "short", "sources").splitlines()]
            if any(len(row) > 1 and row[1] == MIC for row in fields):
                break
            sleep(0.1)
        else:
            raise RuntimeError("The JARVIS echo-cancelled microphone did not appear.")
        yield MIC, SINK
    finally:
        with suppress(subprocess.SubprocessError):
            pulse("unload-module", module)


async def stop_process(process):
    if process.returncode is None:
        with suppress(ProcessLookupError):
            process.kill()
    await process.wait()


@asynccontextmanager
async def microphone(source):
    process = await asyncio.create_subprocess_exec(
        "parec", "--raw", "--format=s16le", f"--rate={SAMPLE_RATE}", "--channels=1",
        "--latency-msec=40", f"--device={source}", stdout=asyncio.subprocess.PIPE,
    )
    frames = asyncio.Queue(maxsize=50)

    def push(frame):
        if frames.full():
            frames.get_nowait()
        frames.put_nowait(frame)

    async def read():
        try:
            while True:
                push(await process.stdout.readexactly(FRAME_BYTES))
        except asyncio.IncompleteReadError:
            push(None)

    reader = asyncio.create_task(read())
    try:
        yield frames
    finally:
        reader.cancel()
        await asyncio.gather(reader, return_exceptions=True)
        await stop_process(process)


async def frame_from(frames):
    frame = await frames.get()
    if frame is None:
        raise RuntimeError("JARVIS lost the microphone stream.")
    return frame


async def play(sink, pcm, rate, channels):
    process = await asyncio.create_subprocess_exec(
        "pacat", "--playback", "--raw", "--format=s16le", f"--rate={rate}",
        f"--channels={channels}", "--latency-msec=40", f"--device={sink}",
        stdin=asyncio.subprocess.PIPE,
    )
    try:
        await process.communicate(pcm)
        if process.returncode:
            raise RuntimeError("JARVIS audio playback ended early.")
    finally:
        await stop_process(process)


async def wait_for_wake(frames, detector):
    detector.reset()
    note('Standby. Say "Hey JARVIS".')
    frames_per_prediction = FRAME_SAMPLES * 2 // FRAME_BYTES
    while True:
        audio = b"".join([await frame_from(frames) for _ in range(frames_per_prediction)])
        if max(detector.predict(np.frombuffer(audio, dtype="<i2")).values(), default=0) >= 0.6:
            note("Wake phrase detected.")
            return


async def listen(frames, timeout=None, started=None):
    vad = webrtcvad.Vad(2)
    preroll = deque(maxlen=12)
    voiced = deque(maxlen=7)
    try:
        async with asyncio.timeout(timeout):
            while True:
                frame = await frame_from(frames)
                preroll.append(frame)
                voiced.append(vad.is_speech(frame, SAMPLE_RATE))
                if sum(voiced) >= 4:
                    break
    except TimeoutError:
        return b""
    if started is not None:
        started.set()
    audio = bytearray(b"".join(preroll))
    silence = 0
    for _ in range(1500):  # up to 30 seconds of continuous speech
        frame = await frame_from(frames)
        audio.extend(frame)
        silence = 0 if vad.is_speech(frame, SAMPLE_RATE) else silence + 1
        if silence >= END_OF_SPEECH_FRAMES:
            break
    return bytes(audio)


def wav(pcm):
    output = io.BytesIO()
    with wave.open(output, "wb") as file:
        file.setparams((1, 2, SAMPLE_RATE, 0, "NONE", "not compressed"))
        file.writeframes(pcm)
    return output.getvalue()


@dataclass
class Turn:
    chat_id: str
    message_id: str
    text: str = ""
    generation_done: bool = False


class WebUI:
    def __init__(self, session, config=None):
        self.session = session
        self.config = config or {}
        self.tools = []
        self.params = {}
        self.system = ""
        self.voice = None
        self.speech_speed = DEFAULT_SPEECH_SPEED
        self.language = "en"
        self.session_id = f"jarvis-voice-{uuid4()}"

    async def check(self):
        async with self.session.get("/api/models") as response:
            model = next((entry for entry in (await response.json())["data"] if entry.get("id") == PRESET), None)
        if model is None:
            raise RuntimeError("The Open WebUI key cannot see the JARVIS preset.")
        meta = (model.get("info") or {}).get("meta") or {}
        self.tools = meta.get("toolIds") or []
        self.voice = (meta.get("tts") or {}).get("voice")

        ui = {}
        try:
            async with self.session.get("/api/v1/users/user/settings") as response:
                ui = (await response.json() or {}).get("ui") or {}
        except aiohttp.ClientResponseError as error:
            if error.status not in {403, 404}:
                raise
            note("Open WebUI account preferences unavailable. Using the JARVIS preset defaults.")

        self.params = {
            key: value for key, value in (ui.get("params") or {}).items()
            if key in CHAT_PARAMS and value is not None
        }
        self.system = ui.get("system") or ""
        audio = ui.get("audio") or {}
        self.language = (audio.get("stt") or {}).get("language") or "en"
        rate = (audio.get("tts") or {}).get("playbackRate")
        rate = self.config.get("speech_rate", rate if rate != 1 else None)
        if type(rate) in (int, float) and 0.25 <= rate <= 4.0:
            self.speech_speed = rate

    async def transcribe(self, pcm):
        form = aiohttp.FormData()
        form.add_field("file", wav(pcm), filename="jarvis-voice.wav", content_type="audio/wav")
        form.add_field("language", self.language)
        async with self.session.post("/api/v1/audio/transcriptions", data=form) as response:
            return (await response.json()).get("text", "").strip()

    async def start(self, messages, previous):
        assistant = str(uuid4())
        parent = previous.message_id if previous else None
        user = {**messages[-1], "id": str(uuid4()), "parentId": parent, "timestamp": int(time())}
        prompt = [{"role": "system", "content": self.system}] if self.system else []
        payload = dict(
            model=PRESET, messages=prompt + messages, stream=True, id=assistant, user_message=user,
            parent_id=parent, chat_id=previous.chat_id if previous else None, session_id=self.session_id,
            tool_ids=self.tools, params=self.params, background_tasks={},
        )
        async with self.session.post("/api/chat/completions", json=payload) as response:
            result = await response.json()
        if not result.get("task_ids") or not result.get("chat_id"):
            raise RuntimeError("Open WebUI did not start a saved JARVIS reply.")
        return Turn(result["chat_id"], assistant)

    async def updates(self, turn):
        async with asyncio.timeout(120):
            while True:
                async with self.session.get(f"/api/v1/chats/{turn.chat_id}") as response:
                    chat = await response.json()
                message = chat["chat"]["history"]["messages"][turn.message_id]
                if message.get("error"):
                    raise RuntimeError("Open WebUI reported an error generating the reply.")
                output = message.get("output")
                if isinstance(output, list) and output:
                    turn.text = "\n".join(
                        part.get("text", "")
                        for item in output if item.get("type") == "message" and item.get("role", "assistant") == "assistant"
                        for part in item.get("content", []) if part.get("type") == "output_text"
                    )
                else:
                    turn.text = message.get("content", "") or ""
                turn.generation_done = message.get("done") is True
                inactive = "task_ids" in chat and not chat["task_ids"]
                yield turn.text, turn.generation_done or inactive
                if turn.generation_done or inactive:
                    return
                await asyncio.sleep(0.25)

    async def speech(self, text):
        payload = {"input": text, "response_format": "wav", "speed": self.speech_speed}
        if self.voice:
            payload["voice"] = self.voice
        async with self.session.post("/api/v1/audio/speech", json=payload) as response:
            audio = await response.read()
        pcm, rate = soundfile.read(io.BytesIO(audio), dtype="int16", always_2d=True)
        return pcm.astype("<i2", copy=False).tobytes(), rate, pcm.shape[1]

    async def stop(self, turn):
        async with self.session.post(f"/api/tasks/chat/{turn.chat_id}/stop", timeout=5) as response:
            await response.read()


def speech_chunks(text, final=False):
    # Keep natural sentence boundaries. Break very long lines at a clause or word.
    while text:
        limit = None
        for point in re.finditer(r"[.!?](?:[\"”’')])?(?=\s|$)|\n+", text):
            if point.end() >= 8 and not ABBREVIATION_END.search(text[:point.end()]):
                limit = point.end()
                break
        if len(text) > 260 and (limit is None or limit > 260):
            clauses = list(re.finditer(r"[,;:]\s+", text[90:260]))
            if clauses:
                limit = 90 + clauses[-1].end()
            else:
                cut = text.rfind(" ", 90, 260)
                limit = cut + 1 if cut != -1 else 260
        if limit is None:
            if final and text.strip():
                yield text
            return
        yield text[:limit]
        text = text[limit:]


async def speak_reply(webui, turn, sink):
    phrases = asyncio.Queue()
    clips = asyncio.Queue()
    prefetch = asyncio.Semaphore(2)
    renders = set()
    generated = asyncio.Event()
    start = monotonic()

    async def read_reply():
        committed = ""
        first = True
        async for text, done in webui.updates(turn):
            text = text.lstrip()
            if first and text:
                note(f"First reply text after {monotonic() - start:.2f} s.")
                first = False
            if done:
                generated.set()
                note(f"Reply generation complete after {monotonic() - start:.2f} s.")
            if text.startswith(committed):
                for phrase in speech_chunks(text[len(committed):], done):
                    committed += phrase
                    spoken = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", phrase).strip(" \t\r\n`*_#")
                    if spoken:
                        phrases.put_nowait(spoken)
        phrases.put_nowait(None)

    async def synthesize():
        while phrase := await phrases.get():
            await prefetch.acquire()
            job = asyncio.create_task(webui.speech(phrase))
            renders.add(job)
            clips.put_nowait(job)
        clips.put_nowait(None)

    async def playback():
        first = True
        while job := await clips.get():
            audio = await job
            renders.discard(job)
            prefetch.release()
            if first:
                state = "complete" if generated.is_set() else "still generating"
                note(f"First playback after {monotonic() - start:.2f} s. Reply {state}.")
                first = False
            await play(sink, *audio)

    tasks = [asyncio.create_task(job()) for job in (read_reply, synthesize, playback)]
    try:
        await asyncio.gather(*tasks)
    finally:
        pending = [*tasks, *renders]
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)


async def reply_and_listen(webui, turn, frames, sink):
    started = asyncio.Event()
    reply = asyncio.create_task(speak_reply(webui, turn, sink))
    command = asyncio.create_task(listen(frames, started=started))
    speaking = asyncio.create_task(started.wait())
    try:
        done, _ = await asyncio.wait({reply, command, speaking}, return_when=asyncio.FIRST_COMPLETED)
        if command in done and not started.is_set():
            return command.result()
        if started.is_set() and not reply.done():
            reply.cancel()
            await asyncio.gather(reply, return_exceptions=True)
            if not turn.generation_done:
                await webui.stop(turn)
            note("Reply interrupted.")
        elif reply in done:
            reply.result()
            try:
                await asyncio.wait_for(started.wait(), FOLLOWUP_SECONDS)
            except TimeoutError:
                return b""
        return await command
    finally:
        for task in (reply, command, speaking):
            task.cancel()
        await asyncio.gather(reply, command, speaking, return_exceptions=True)


async def cancel_turn(webui, starting):
    with suppress(aiohttp.ClientError, TimeoutError, RuntimeError):
        turn = await starting
        if not turn.generation_done:
            await webui.stop(turn)


async def conversation(webui, frames, sink, cleanup):
    ticks = np.arange(1280) / SAMPLE_RATE
    cue = (1800 * np.sin(2 * np.pi * 523 * ticks) * np.sin(np.pi * ticks / ticks[-1])).astype("<i2")
    await play(sink, cue.tobytes(), SAMPLE_RATE, 1)
    messages = []
    previous = None
    audio = await listen(frames, FOLLOWUP_SECONDS)
    while audio:
        start = monotonic()
        text = await webui.transcribe(audio)
        note(f"Transcription ready after {monotonic() - start:.2f} s.")
        if previous is None:
            text = WAKE_LEAD.sub("", text, count=1).strip()
        normalized = text.casefold().rstrip(".!?")
        if normalized in {"go to sleep", "go on standby", "goodbye", "goodbye jarvis"}:
            return
        if not text or normalized == "stop":
            audio = await listen(frames, FOLLOWUP_SECONDS)
            continue
        messages.append({"role": "user", "content": text})
        starting = asyncio.create_task(webui.start(messages, previous))
        try:
            previous = await asyncio.shield(starting)
            audio = await reply_and_listen(webui, previous, frames, sink)
        except asyncio.CancelledError:
            # Rearm the microphone while any submitted request is cancelled on the server.
            task = asyncio.create_task(cancel_turn(webui, starting))
            cleanup.add(task)
            task.add_done_callback(cleanup.discard)
            raise
        except Exception:
            await cancel_turn(webui, starting)
            raise
        messages.append({"role": "assistant", "content": previous.text})


async def run_voice(webui, frames, sink, detector):
    loop = asyncio.get_running_loop()
    service = asyncio.current_task()
    cleanup = set()
    active = None

    def standby():
        if active is not None and not active.done() and not active.cancelling():
            active.cancel()

    loop.add_signal_handler(signal.SIGUSR1, standby)
    try:
        while True:
            await wait_for_wake(frames, detector)
            active = asyncio.create_task(conversation(webui, frames, sink, cleanup))
            try:
                await active
            except asyncio.CancelledError:
                if service.cancelling():
                    raise
                note("Standby requested by hotkey.")
            except (aiohttp.ClientError, TimeoutError) as error:
                note(f"Voice request failed ({type(error).__name__}); returning to standby.")
            finally:
                active = None
    finally:
        loop.remove_signal_handler(signal.SIGUSR1)
        await asyncio.gather(*cleanup, return_exceptions=True)


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify the Open WebUI credential and preset without using audio.")
    args = parser.parse_args()
    if not args.check:
        loop = asyncio.get_running_loop()
        loop.add_signal_handler(signal.SIGTERM, asyncio.current_task().cancel)
        loop.add_signal_handler(signal.SIGUSR1, lambda: None)  # Still starting up.
    directory = Path(__file__).resolve().parent
    config = json.loads((directory / "config.json").read_text())
    credential = (directory / "api-key").read_text().strip()
    ssl_context = ssl.create_default_context()
    if config.get("ca_file"):
        ssl_context.load_verify_locations(cafile=config["ca_file"])
    timeout = aiohttp.ClientTimeout(total=35, connect=5)
    async with aiohttp.ClientSession(
        base_url=WEBUI, headers={"Authorization": f"Bearer {credential}"}, raise_for_status=True,
        connector=aiohttp.TCPConnector(ssl=ssl_context), timeout=timeout,
    ) as session:
        webui = WebUI(session, config)
        await webui.check()
        if args.check:
            note("Open WebUI authenticated. The JARVIS preset is available.")
            return
        detector = build_detector(directory / "models")
        with audio_devices(config) as (source, sink):
            async with microphone(source) as frames:
                await run_voice(webui, frames, sink, detector)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, asyncio.CancelledError):
        pass
