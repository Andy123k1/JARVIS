// ==UserScript==
// @name         JARVIS Custom Voice Pilot
// @match        https://ai.home/*
// @run-at       document-start
// @grant        none
// @inject-into  page
// @noframes
// ==/UserScript==

(() => {
    const token = "__JARVIS_VOICE_TOKEN__";
    if (!/^[a-f0-9]{64}$/.test(token)) return;
    const url = new URL(location.href);
    const activation = "jarvis-local-voice";
    if (url.pathname === "/" && url.searchParams.get("models") === "jarvis" && url.hash === "#jarvis-custom-voice") {
        sessionStorage.setItem(activation, token);
        url.hash = "";
        history.replaceState(history.state, "", url);
    }
    if (sessionStorage.getItem(activation) !== token) return;

    const originalFetch = window.fetch.bind(window);
    window.fetch = async (input, options) => {
        if (typeof input === "string" && options?.method === "POST" && typeof options.body === "string") {
            const target = new URL(input, location.href);
            const selected = document.getElementById("model-selector-model-button");
            if (target.origin === location.origin && target.pathname === "/api/v1/audio/speech" &&
                selected && /\bJARVIS\b/i.test(selected.textContent)) {
                try {
                    const request = JSON.parse(options.body);
                    const audio = await originalFetch("http://127.0.0.1:8766/speech", {
                        method: "POST", mode: "cors", credentials: "omit", redirect: "error",
                        headers: {"Authorization": `Bearer ${token}`, "Content-Type": "application/json"},
                        body: JSON.stringify({input: request.input}), signal: AbortSignal.timeout(45000),
                    });
                    if (audio.ok && audio.headers.get("Content-Type") === "audio/wav") return audio;
                } catch {
                    // The normal Open WebUI speech request remains available below.
                }
            }
        }
        return originalFetch(input, options);
    };
})();
