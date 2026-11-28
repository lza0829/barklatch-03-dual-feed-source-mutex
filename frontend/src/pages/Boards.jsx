import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Boards() {
  const [rows, setRows] = useState([]);
  const [name, setName] = useState("新板");
  const [timeoutSec, setTimeoutSec] = useState(8);
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");

  const load = async () => {
    setErr("");
    try {
      setRows(await api.boards());
    } catch (e) {
      setErr(String(e.message || e));
    }
  };

  useEffect(() => {
    load();
  }, []);

  const create = async () => {
    setErr("");
    setMsg("");
    try {
      await api.createBoard({ name, timeout_sec: Number(timeoutSec), note: "" });
      setMsg("已登记");
      await load();
    } catch (e) {
      setErr(String(e.message || e));
    }
  };

  const retire = async (id) => {
    setErr("");
    setMsg("");
    try {
      await api.retireBoard(id);
      setMsg(`已撤 #${id}`);
      await load();
    } catch (e) {
      setErr(String(e.message || e));
    }
  };

  return (
    <div className="page">
      <h1>板卡册</h1>
      <p className="sub">登记板卡与看门狗超时。撤册时若有未收口漏喂或开窗会硬拒。</p>
      <div className="panel">
        <div className="row">
          <input value={name} onChange={(e) => setName(e.target.value)} placeholder="板名" />
          <input
            type="number"
            value={timeoutSec}
            onChange={(e) => setTimeoutSec(e.target.value)}
            style={{ width: 100 }}
          />
          <button onClick={create}>登记板卡</button>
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
              <th>名称</th>
              <th>超时</th>
              <th>闩态</th>
              <th>世代</th>
              <th>最后喂狗</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td className="mono">{r.id}</td>
                <td>{r.name}</td>
                <td className="mono">{r.timeout_sec}s</td>
                <td>
                  <span className={`tag ${r.latch_state === "开闩" ? "open" : "tripped"}`}>{r.latch_state}</span>
                </td>
                <td className="mono">{r.feed_generation}</td>
                <td className="mono">{r.last_feed_at}</td>
                <td>
                  <button className="ghost" onClick={() => retire(r.id)}>
                    撤册
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
