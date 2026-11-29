import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Feeds() {
  const [boards, setBoards] = useState([]);
  const [ticks, setTicks] = useState([]);
  const [holds, setHolds] = useState([]);
  const [boardId, setBoardId] = useState(1);
  const [extendSec, setExtendSec] = useState("");
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");

  const load = async () => {
    setErr("");
    try {
      const b = await api.boards();
      setBoards(b);
      setTicks(await api.feeds());
      setHolds(await api.holds());
      if (b.length && !b.find((x) => x.id === boardId)) setBoardId(b[0].id);
    } catch (e) {
      setErr(String(e.message || e));
    }
  };

  useEffect(() => {
    load();
  }, []);

  const run = async (fn, ok) => {
    setErr("");
    setMsg("");
    try {
      const r = await fn();
      setMsg(ok(r));
      await load();
    } catch (e) {
      setErr(String(e.message || e));
    }
  };

  const feed = (source) =>
    run(
      () =>
        api.feed({
          board_id: Number(boardId),
          source,
          ...(extendSec !== "" ? { extend_sec: Number(extendSec) } : {}),
        }),
      (r) => (r.结果 === "开喂" ? `开喂入册，世代${r.世代}` : `并喂延占${r.延占秒}s，同代${r.世代}`)
    );

  const settle = (outcome) =>
    run(
      () => api.settleFeed({ board_id: Number(boardId), outcome, reason: outcome === "败" ? "回执失败" : "" }),
      (r) => (r.结果 === "已回滚" ? `已回滚，世代快照还原为${r.板.feed_generation}` : "已收口")
    );

  const liveHold = holds.find((h) => h.board_id === Number(boardId) && h.有效状态 === "未收口");
  const boardHolds = holds.filter((h) => h.board_id === Number(boardId));

  return (
    <div className="page">
      <h1>喂狗节拍</h1>
      <p className="sub">
        钉死并喂臂：有未收口占用时后拍并入同代延占，不另起世代；占用收回后再喂开新拍。开喂前没有臂选择菜单。
      </p>
      <div className="panel">
        <div className="row">
          <select value={boardId} onChange={(e) => setBoardId(Number(e.target.value))}>
            {boards.map((b) => (
              <option key={b.id} value={b.id}>
                #{b.id} {b.name}
              </option>
            ))}
          </select>
          <button onClick={() => feed("人工")}>人工喂狗</button>
          <button onClick={() => feed("旁路")}>旁路喂狗</button>
          <input
            type="number"
            min="1"
            placeholder="延占秒(并喂)"
            value={extendSec}
            onChange={(e) => setExtendSec(e.target.value)}
            style={{ width: 120 }}
          />
          <button className="ghost" onClick={() => settle("成")}>
            回执成·收口
          </button>
          <button className="danger" onClick={() => settle("败")}>
            回执败·回滚
          </button>
          <button className="ghost" onClick={load}>
            刷新
          </button>
        </div>
        {liveHold ? (
          <p className="sub" style={{ margin: "8px 0 0" }}>
            活令牌：占用#{liveHold.id} 世代{liveHold.generation} 来源{liveHold.source} 剩余{liveHold.剩余秒}
            s（占用至 {liveHold.lease_until}） 累计延占{liveHold.extended_sec}s 并喂{liveHold.merge_count}次
            {liveHold.自洽 ? " · 自洽" : " · 不自洽！"} → 再喂并入同代
          </p>
        ) : (
          <p className="sub" style={{ margin: "8px 0 0" }}>
            当前无活令牌 → 再喂开新拍另起世代
          </p>
        )}
        {err && <div className="err">{err}</div>}
        {msg && <div className="ok">{msg}</div>}
      </div>
      <div className="panel">
        <h3>占用流水 · 板#{boardId}</h3>
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>世代</th>
              <th>状态(重放)</th>
              <th>来源</th>
              <th>开拍</th>
              <th>占用至</th>
              <th>基础s</th>
              <th>延占s</th>
              <th>并喂</th>
              <th>收口方式</th>
            </tr>
          </thead>
          <tbody>
            {boardHolds.map((h) => (
              <tr key={h.id}>
                <td className="mono">{h.id}</td>
                <td className="mono">{h.generation}</td>
                <td>
                  <span className={`tag ${h.有效状态 === "未收口" ? "open" : "tripped"}`}>{h.有效状态}</span>
                </td>
                <td>{h.source}</td>
                <td className="mono">{h.opened_at}</td>
                <td className="mono">{h.lease_until}</td>
                <td className="mono">{h.base_lease_sec}</td>
                <td className="mono">{h.extended_sec}</td>
                <td className="mono">{h.merge_count}</td>
                <td>{h.settle_kind || "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="panel">
        <h3>拍流水</h3>
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>板</th>
              <th>世代</th>
              <th>类别</th>
              <th>来源</th>
              <th>延占s</th>
              <th>占用#</th>
              <th>时间</th>
            </tr>
          </thead>
          <tbody>
            {ticks.map((t) => (
              <tr key={t.id}>
                <td className="mono">{t.id}</td>
                <td className="mono">{t.board_id}</td>
                <td className="mono">{t.generation}</td>
                <td>{t.kind}</td>
                <td>{t.source}</td>
                <td className="mono">{t.extend_sec}</td>
                <td className="mono">{t.hold_id ?? "—"}</td>
                <td className="mono">{t.at}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
