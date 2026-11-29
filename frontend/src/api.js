async function req(path, options = {}) {
  const res = await fetch(`/api${path}`, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const text = await res.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = { raw: text };
  }
  if (!res.ok) {
    const msg = data?.detail || data?.raw || res.statusText;
    throw new Error(typeof msg === "string" ? msg : JSON.stringify(msg));
  }
  return data;
}

export const api = {
  health: () => req("/健康"),
  boards: () => req("/板卡"),
  createBoard: (body) => req("/板卡", { method: "POST", body: JSON.stringify(body) }),
  retireBoard: (id) => req(`/板卡/${id}/撤册`, { method: "POST" }),
  feeds: (boardId) => req(boardId ? `/节拍?board_id=${boardId}` : "/节拍"),
  feed: (body) => req("/节拍/喂狗", { method: "POST", body: JSON.stringify(body) }),
  settleFeed: (body) => req("/节拍/收口", { method: "POST", body: JSON.stringify(body) }),
  holds: (boardId) => req(boardId ? `/占用?board_id=${boardId}` : "/占用"),
  changeTimeout: (id, body) => req(`/板卡/${id}/改超时`, { method: "POST", body: JSON.stringify(body) }),
  alignBoard: (id) => req(`/对读/板/${id}`),
  latchEvents: (boardId) => req(boardId ? `/闩事件?board_id=${boardId}` : "/闩事件"),
  trip: (body) => req("/闩/扳闩", { method: "POST", body: JSON.stringify(body) }),
  recover: (body) => req("/闩/恢复", { method: "POST", body: JSON.stringify(body) }),
  windows: (boardId) => req(boardId ? `/复位窗?board_id=${boardId}` : "/复位窗"),
  writes: (boardId) => req(boardId ? `/写口?board_id=${boardId}` : "/写口"),
  tryWrite: (body) => req("/写口/试写", { method: "POST", body: JSON.stringify(body) }),
  miss: (boardId) => req(boardId ? `/漏喂?board_id=${boardId}` : "/漏喂"),
  closeMiss: (body) => req("/漏喂/关闭", { method: "POST", body: JSON.stringify(body) }),
  align: () => req("/对读"),
  settings: () => req("/板规"),
  setSetting: (body) => req("/板规", { method: "POST", body: JSON.stringify(body) }),
  events: () => req("/事件"),
};
