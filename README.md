# JARVIS

JARVIS is a local-first personal assistant built around Open WebUI and Ollama. The current preset uses Qwen3 14B, a portable personality prompt, and Whisper and Kokoro for speech.

## Current setup

- **Project checkpoints.** Open WebUI reads saved project progress from n8n and PostgreSQL. A save requires approval in the chat and checks the saved revision before writing. [Checkpoint workflows](workflows/CHECKPOINT_SAVE.md)
- **Conversation memory.** Honcho captures saved JARVIS conversations under separate user and assistant peers. Cross-chat recall and Adaptive Dialectic passed live checks. The repository also includes owner controls for reviewing, correcting, excluding, and deleting memory. [Honcho installation and maintenance](memory/honcho/README.md)
- **PersonaForge Pilot.** A separate Open WebUI preset gives Qwen a structured JARVIS style prompt and relevant Honcho evidence. Typed banter and recall passed live checks. Varied regeneration is the current priority, followed by persistent personality development and local Qwen fine-tuning. [Pilot architecture](PERSONALITY_ARCHITECTURE.md) · [Training strategy](TRAINING_STRATEGY.md)
- **Hands-free voice.** The CachyOS service listens for “Hey JARVIS” with the browser closed, speaks replies as text arrives, and supports interruption. Five-second standby was enabled on the desktop. The Hyprland shortcut repair supports Lua and legacy configs and still needs a live desktop check. [Voice setup](voice/README.md)

## Project files

- [Project status](PROJECT_STATUS.md) records the deployment, test results, and remaining checks.
- [Roadmap](JARVIS_ROADMAP.md) describes the architecture and later work.
- [Personality prompt](identity/personality.yaml) defines JARVIS's conversational style and checkpoint behavior.
- [Benchmarks](benchmarks/README.md) cover Ollama generation, PersonaForge, memory retrieval, and resource use.
- [ReMe pilot](memory/reme/README.md) documents the experimental procedure lookup. Deployment is deferred.
