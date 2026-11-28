import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Writes() {
  const [boards, setBoards] = useState([]);
  const [rows, setRows] = useState([]);
  const [boardId, setBoardId] = useState(1);
  const [payload, setPayload] = useState("cfg=1");
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");

  const load = async () => {
    setErr("");
    try {
      setBoards(await api.boards());
      setRows(await api.writes());
    } catch (e) {
      setErr(String(e.message || e));
    }
  };

  useEffect(() => {
    load();
  }, []);

  const tryWrite = async () => {
    setErr("");
    setMsg("");
    try {
      await api.tryWrite({ board_id: Number(boardId), payload });
      setMsg("写成");
      await load();
    } catch (e) {
      setErr(String(e.message || e));
      await load();
    }
  };

  return (
    <div className="page">
      <h1>业务写口</h1>
      <p className="sub">试探板侧业务写。复位窗禁写或已扳闩时应拒写并留痕。</p>
      <div className="panel">
        <div className="row">
          <select value={boardId} onChange={(e) => setBoardId(Number(e.target.value))}>
            {boards.map((b) => (
              <option key={b.id} value={b.id}>
                #{b.id} {b.name}
              </option>
            ))}
          </select>
          <input value={payload} onChange={(e) => setPayload(e.target.value)} style={{ minWidth: 180 }} />
          <button onClick={tryWrite}>试写</button>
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
              <th>载荷</th>
              <th>结果</th>
              <th>备注</th>
              <th>时间</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td className="mono">{r.id}</td>
                <td className="mono">{r.board_id}</td>
                <td className="mono">{r.payload}</td>
                <td>{r.result}</td>
                <td>{r.note}</td>
                <td className="mono">{r.at}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
