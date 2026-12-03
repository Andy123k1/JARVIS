(() => {
    globalThis.stopJarvisTiming?.();
    const controller = new AbortController();
    const answerSelector = '.chat-assistant [id="response-content-container"]';
    const listener = {capture: true, signal: controller.signal};
    let sample;
    let turn = 0;

    function answers() {
        return [...document.querySelectorAll(answerSelector)].map(content => ({
            content,
            message: content.closest('[id^="message-"]'),
        }));
    }

    function mark(label) {
        if (sample.measured.has(label)) return;
        sample.measured.add(label);
        const elapsed = ((performance.now() - sample.sentAt) / 1000).toFixed(2);
        console.log(`JARVIS timing ${sample.turn} | ${label} ${elapsed} s`);
    }

    const observer = new MutationObserver(() => {
        if (!sample) return;
        const answer = answers().find(({message}) => message && !sample.existing.has(message.id));
        if (!answer || !/[\p{L}\p{N}]/u.test(answer.content.innerText)) return;
        mark('first text');
        if (document.getElementById(`speak-button-${answer.message.id.slice('message-'.length)}`)) {
            mark('reply complete');
        }
    });
    observer.observe(document.body, {childList: true, characterData: true, subtree: true});

    document.addEventListener('click', event => {
        if (!event.target.closest('#send-message-button')) return;
        sample = {
            turn: ++turn,
            sentAt: performance.now(),
            existing: new Set(answers().map(({message}) => message?.id)),
            measured: new Set(),
        };
    }, listener);

    document.addEventListener('playing', event => {
        const audio = event.target;
        if (sample?.measured.has('first text') && audio instanceof HTMLAudioElement &&
            audio.currentSrc.startsWith('blob:')) {
            mark('audio start');
        }
    }, listener);

    globalThis.stopJarvisTiming = () => {
        controller.abort();
        observer.disconnect();
        delete globalThis.stopJarvisTiming;
    };
    console.log('JARVIS timing ready. Click Send in Open WebUI.');
})();
