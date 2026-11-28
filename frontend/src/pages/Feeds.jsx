import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Feeds() {
  const [boards, setBoards] = useState([]);
  const [ticks, setTicks] = useState([]);
  const [boardId, setBoardId] = useState(1);
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");

  const load = async () => {
    setErr("");
    try {
      const b = await api.boards();
      setBoards(b);
      setTicks(await api.feeds());
      if (b.length && !b.find((x) => x.id === boardId)) setBoardId(b[0].id);
    } catch (e) {
      setErr(String(e.message || e));
    }
  };

  useEffect(() => {
    load();
  }, []);

  const feed = async () => {
    setErr("");
    setMsg("");
    try {
      await api.feed({ board_id: Number(boardId), source: "人工" });
      setMsg("已喂狗");
      await load();
    } catch (e) {
      setErr(String(e.message || e));
    }
  };

  return (
    <div className="page">
      <h1>喂狗节拍</h1>
      <p className="sub">每记一拍刷新最后喂狗时刻。已扳闩时须先恢复才能继续喂。</p>
      <div className="panel">
        <div className="row">
          <select value={boardId} onChange={(e) => setBoardId(Number(e.target.value))}>
            {boards.map((b) => (
              <option key={b.id} value={b.id}>
                #{b.id} {b.name}
              </option>
            ))}
          </select>
          <button onClick={feed}>打一记喂狗</button>
          <button className="ghost" onClick={load}>
            刷新
          </button>
        </div>
        <div className="tick-strip">
          {ticks.slice(0, 16).map((t) => (
            <div key={t.id} className="tick on" title={`#${t.board_id} g${t.generation}`} />
          ))}
        </div>
        {err && <div className="err">{err}</div>}
        {msg && <div className="ok">{msg}</div>}
      </div>
      <div className="panel">
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>板</th>
              <th>世代</th>
              <th>来源</th>
              <th>时间</th>
            </tr>
          </thead>
          <tbody>
            {ticks.map((t) => (
              <tr key={t.id}>
                <td className="mono">{t.id}</td>
                <td className="mono">{t.board_id}</td>
                <td className="mono">{t.generation}</td>
                <td>{t.source}</td>
                <td className="mono">{t.at}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
