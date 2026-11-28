import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Windows() {
  const [rows, setRows] = useState([]);
  const [err, setErr] = useState("");

  const load = async () => {
    setErr("");
    try {
      setRows(await api.windows());
    } catch (e) {
      setErr(String(e.message || e));
    }
  };

  useEffect(() => {
    load();
  }, []);

  return (
    <div className="page">
      <h1>复位窗</h1>
      <p className="sub">扳闩后开窗。开窗且禁写时，业务写口应拒写。</p>
      <div className="panel">
        <div className="row">
          <button className="ghost" onClick={load}>
            刷新
          </button>
        </div>
        {err && <div className="err">{err}</div>}
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>板</th>
              <th>状态</th>
              <th>禁写</th>
              <th>开窗</th>
              <th>关窗</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td className="mono">{r.id}</td>
                <td className="mono">{r.board_id}</td>
                <td>
                  <span className={`tag ${r.status === "开窗" ? "tripped" : "open"}`}>{r.status}</span>
                </td>
                <td className="mono">{r.forbid_write ? "是" : "否"}</td>
                <td className="mono">{r.opened_at}</td>
                <td className="mono">{r.closes_at || "-"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
