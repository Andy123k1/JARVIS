# Voice on technical answers (Qwen3 14B, live Pilot 0.5.2 delivery path, aggregates only)

Owner (2026-12-10): replies are clear but read like any chatbot on technical turns ("Sir, and then answer");
asked for more vivid wording. Probe: [personaforge_voice_probe.py](../personaforge_voice_probe.py), 6 help
questions (Plex, Home Assistant, Pi, Proxmox disk, VRAM, frustrated NAS), 3 samples per arm, owner's 8 rules.

| Arm | Stock phrases per reply | Closing offers (of 18) | Mean length | Promises |
| --- | --- | --- | --- | --- |
| installed | 1.4 | 10 | 458 | 0 |
| voice_system (VOICE in the guidance) | 0.6 | 6 | 305 | 0 |
| voice_late (VOICE after the message) | 0.5 | 4 | 334 | 0 |
| voice_profile (tone markers rewritten) | 1.2 | 9 | 427 | 0 |

Blind owner pick (sample 1 of installed, voice_system and voice_late, shuffled): voice_system 5 of 6,
voice_late 1, installed 0. Shipped as Pilot 0.5.3: VOICE in the guidance on help turns, not on break turns.
Profile tone markers alone change little; a distinct voice is a fine-tuning target (M10), and the picked replies
are candidate examples. One livelier reply overstated VRAM headroom; accuracy still needs watching.

## Round 2 and 3 (owner's seven homelab questions, Pilot 0.5.4 installed, 3 samples)

| Arm | Stock phrases per reply | Hedges | "Restart" fallback | Closing offers | Practical help | Borrowed from examples |
| --- | --- | --- | --- | --- | --- | --- |
| installed (VOICE) | 0.7 | 10 | 7 | 4 | 16 | - |
| examples on nearby topics | 0.1 | 0 | 4 | 2 | 19 | NAS 2/3 reused the printer example's DHCP fix |
| examples on far topics (car, spreadsheet, bike) | 0.1 | 7 | 6 | 1 | 19 | none |

Owner's blind pick in round 2: nearby examples 4 of 7. Shipped the far-topic examples as Pilot 0.5.5 (no borrowing).
Wit stays rare (one "nudge", one "overly zealous") and the setup misses remain (AdGuard "on your phone", SoulSync
treated as a website); the first is a fine-tuning target, the second waits for the documentation integration.
