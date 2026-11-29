import React, { useEffect, useState } from "react";
import { api } from "../api";

function TimeoutCell({ row, onSaved, onError }) {
  const [val, setVal] = useState(row.timeout_sec);
  const save = async () => {
    try {
      await api.changeTimeout(row.id, { timeout_sec: Number(val) });
      onSaved(`板#${row.id} 超时→${val}s（不回写在册占用）`);
    } catch (e) {
      onError(String(e.message || e));
    }
  };
  return (
    <span className="row" style={{ gap: 4, margin: 0 }}>
      <input
        type="number"
        min="1"
        max="120"
        value={val}
        onChange={(e) => setVal(e.target.value)}
        style={{ width: 64 }}
      />
      <button className="ghost" onClick={save}>
        改超时
      </button>
    </span>
  );
}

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
      <p className="sub">
        世代列与占用列同屏协同：占用为读侧重放投影。改超时只影响后续开喂与默认延占，不回写在册占用。
      </p>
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
              <th>占用(重放)</th>
              <th>最后喂狗</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td className="mono">{r.id}</td>
                <td>{r.name}</td>
                <td>
                  <TimeoutCell
                    row={r}
                    onSaved={(m) => {
                      setMsg(m);
                      load();
                    }}
                    onError={setErr}
                  />
                </td>
                <td>
                  <span className={`tag ${r.latch_state === "开闩" ? "open" : "tripped"}`}>{r.latch_state}</span>
                </td>
                <td className="mono">{r.feed_generation}</td>
                <td>
                  {r.占用 ? (
                    <span className={`tag ${r.占用.有效状态 === "未收口" ? "open" : "tripped"}`}>
                      {r.占用.有效状态} g{r.占用.generation}
                      {r.占用.有效状态 === "未收口" ? ` 剩${r.占用.剩余秒}s 延${r.占用.extended_sec}s` : ""}
                    </span>
                  ) : (
                    <span className="mono" style={{ color: "var(--muted)" }}>无占用</span>
                  )}
                </td>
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
