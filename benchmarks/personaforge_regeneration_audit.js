(async () => {
  const token = localStorage.getItem("token");
  const chat = location.pathname.match(/\/c\/([a-f0-9-]{36})/i)?.[1];
  if (!token || !chat) throw Error("Open the saved spreadsheet Pilot chat in your signed-in admin tab.");
  async function read(path) {
    const response = await fetch(path, {headers: {Authorization: "Bearer " + token}});
    if (!response.ok) throw Error(path + " returned HTTP " + response.status);
    return response.json();
  }
  const id = "jarvis-personaforge-pilot";
  const filter = "jarvis_personaforge_pilot";
  const [saved, models, fn] = await Promise.all([
    read("/api/v1/chats/" + chat), read("/api/v1/models/all"), read("/api/v1/functions/id/" + filter)
  ]);
  const preset = models.find(row => row.id === id);
  const base = models.find(row => row.id === preset?.base_model_id);
  const messages = saved.chat?.history?.messages || {};
  const turn = Object.values(messages).find(row => row.role === "user" &&
    row.content === "I made a spreadsheet to decide what to do with my free time.");
  if (!turn) throw Error("Spreadsheet turn not found. Open the chat with the repeated reply.");
  const replies = (turn.childrenIds || []).map(key => messages[key]).filter(row =>
    row?.role === "assistant" && row.done === true && !row.error && row.model === id);
  const version = fn.content.match(/^version:\s*(.+)$/m)?.[1];
  console.log("Pilot regeneration", {
    version,
    approachRegeneration: version === "0.1.4" || fn.content.includes("# JARVIS Pilot approach regeneration 1"),
    filterActive: !!fn.is_active && !!preset?.meta?.filterIds?.includes(filter),
    savedReplies: replies.length,
    distinctText: new Set(replies.map(row => String(row.content).trim())).size,
    modelColumns: replies.map(row => row.modelIdx || 0),
    presetTemperature: preset?.params?.temperature ?? null,
    savedSeedOverrides: [preset, base].map(row => row?.params?.custom_params?.seed ?? row?.params?.seed ?? null)
  });
})().catch(error => console.error(error.message));
