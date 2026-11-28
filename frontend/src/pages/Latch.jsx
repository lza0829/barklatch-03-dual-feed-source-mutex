import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Latch() {
  const [boards, setBoards] = useState([]);
  const [events, setEvents] = useState([]);
  const [boardId, setBoardId] = useState(1);
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");

  const load = async () => {
    setErr("");
    try {
      setBoards(await api.boards());
      setEvents(await api.latchEvents());
    } catch (e) {
      setErr(String(e.message || e));
    }
  };

  useEffect(() => {
    load();
  }, []);

  const trip = async () => {
    setErr("");
    setMsg("");
    try {
      await api.trip({ board_id: Number(boardId), reason: "超时未喂" });
      setMsg("已扳闩并开复位窗");
      await load();
    } catch (e) {
      setErr(String(e.message || e));
    }
  };

  const recover = async () => {
    setErr("");
    setMsg("");
    try {
      await api.recover({ board_id: Number(boardId), reason: "人工恢复" });
      setMsg("已恢复，世代+1");
      await load();
    } catch (e) {
      setErr(String(e.message || e));
    }
  };

  return (
    <div className="page">
      <h1>复位闩</h1>
      <p className="sub">超时未喂可扳闩；扳闩同时开复位窗并挂漏喂待补。恢复后节拍世代递增。</p>
      <div className="panel">
        <div className="row">
          <select value={boardId} onChange={(e) => setBoardId(Number(e.target.value))}>
            {boards.map((b) => (
              <option key={b.id} value={b.id}>
                #{b.id} {b.name} · {b.latch_state}
              </option>
            ))}
          </select>
          <button className="danger" onClick={trip}>
            扳闩
          </button>
          <button onClick={recover}>恢复开闩</button>
          <button className="ghost" onClick={load}>
            刷新
          </button>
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
              <th>动作</th>
              <th>世代</th>
              <th>详情</th>
              <th>时间</th>
            </tr>
          </thead>
          <tbody>
            {events.map((e) => (
              <tr key={e.id}>
                <td className="mono">{e.id}</td>
                <td className="mono">{e.board_id}</td>
                <td>{e.action}</td>
                <td className="mono">{e.generation}</td>
                <td>{e.detail}</td>
                <td className="mono">{e.at}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
