// ==UserScript==
// @name         JARVIS Wake Handoff
// @match        https://ai.home/*
// @run-at       document-start
// @grant        none
// @noframes
// ==/UserScript==

(() => {
    const token = "__JARVIS_WAKE_TOKEN__";
    const url = new URL(location.href);
    if (!/^[a-f0-9]{64}$/.test(token) || url.pathname !== "/" ||
        url.searchParams.get("models") !== "jarvis" || url.hash !== `#jarvis-wake=${token}`) return;

    url.hash = "";
    history.replaceState(history.state, "", url);
    const deadline = performance.now() + 15000;
    const timer = setInterval(() => {
        if (location.href !== url.href || performance.now() >= deadline) {
            clearInterval(timer);
            return;
        }
        const model = document.getElementById("model-selector-model-button");
        const buttons = document.querySelectorAll('button[aria-label="Voice mode"]');
        if (!model || !/\bJARVIS\b/i.test(model.textContent) || buttons.length !== 1 || buttons[0].disabled) return;
        clearInterval(timer);
        buttons[0].click();
    }, 200);
})();
