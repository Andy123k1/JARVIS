(async () => {
  const restore = false;
  const token = localStorage.getItem("token");
  const id = "jarvis-personaforge-pilot";
  const key = "jarvis_pilot_capabilities_before_builtin_off";
  async function api(url, data) {
    const response = await fetch(url, {
      method: data === undefined ? "GET" : "POST",
      headers: {Authorization: "Bearer " + token, "Content-Type": "application/json"},
      body: data === undefined ? undefined : JSON.stringify(data)
    });
    if (!response.ok) throw Error(url + " returned HTTP " + response.status);
    return response.json();
  }
  const preset = (await api("/api/v1/models/all")).find(row => row.id === id);
  if (!preset || preset.base_model_id !== "qwen3:14b") throw Error("Could not find the Pilot preset.");
  const current = preset.meta?.capabilities ?? null;
  let next;
  if (restore) {
    const saved = localStorage.getItem(key);
    if (saved === null) throw Error("No saved Pilot capabilities in this browser.");
    next = JSON.parse(saved);
  } else {
    if (current && current.builtin_tools === false) { console.log("Built-in tools are already off for the Pilot."); return; }
    localStorage.setItem(key, JSON.stringify(current));
    next = {...(current || {}), builtin_tools: false};
  }
  const meta = {...preset.meta};
  if (next === null) delete meta.capabilities; else meta.capabilities = next;
  const updated = await api("/api/v1/models/model/update", {...preset, meta});
  const after = updated?.meta?.capabilities ?? null;
  if (JSON.stringify(after) !== JSON.stringify(next) || updated?.params?.system !== preset.params?.system)
    throw Error("Pilot preset verification failed.");
  console.log(restore ? "Pilot capabilities restored." : "Built-in tools turned off for the Pilot only. Set restore to true and paste again to undo.");
})().catch(error => console.error("Pilot built-in tools:", error.message));
