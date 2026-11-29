import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Align() {
  const [data, setData] = useState(null);
  const [boardId, setBoardId] = useState(null);
  const [dual, setDual] = useState(null);
  const [err, setErr] = useState("");

  const load = async () => {
    setErr("");
    try {
      const d = await api.align();
      setData(d);
      const first = boardId ?? d.板卡投影?.[0]?.id ?? null;
      setBoardId(first);
      if (first != null) setDual(await api.alignBoard(first));
    } catch (e) {
      setErr(String(e.message || e));
    }
  };

  const pick = async (id) => {
    setBoardId(id);
    setErr("");
    try {
      setDual(await api.alignBoard(id));
    } catch (e) {
      setErr(String(e.message || e));
    }
  };

  useEffect(() => {
    load();
  }, []);

  return (
    <div className="page">
      <h1>对读屏</h1>
      <p className="sub">
        板卡、占用、开窗、漏喂、节拍同屏互证。占用按钉死口径（{data?.口径 || "…"}臂）重放：活令牌在册→再喂并入同代，收回→开新拍。
      </p>
      <div className="panel">
        <div className="row">
          <button className="ghost" onClick={load}>
            刷新对读
          </button>
        </div>
        {err && <div className="err">{err}</div>}
      </div>
      {data && (
        <>
          <div className="panel">
            <h3>占用投影</h3>
            <table>
              <thead>
                <tr>
                  <th>板</th>
                  <th>状态</th>
                  <th>世代</th>
                  <th>来源</th>
                  <th>占用至</th>
                  <th>剩余s</th>
                  <th>延占s</th>
                  <th>并喂</th>
                  <th>自洽</th>
                  <th>再喂去向</th>
                </tr>
              </thead>
              <tbody>
                {data.占用投影?.map((p) => (
                  <tr key={p.板}>
                    <td className="mono">#{p.板}</td>
                    <td>
                      <span className={`tag ${p.状态 === "未收口" ? "open" : "tripped"}`}>{p.状态}</span>
                    </td>
                    <td className="mono">{p.世代 ?? "—"}</td>
                    <td>{p.来源 ?? "—"}</td>
                    <td className="mono">{p.占用至 ?? "—"}</td>
                    <td className="mono">{p.剩余秒 ?? "—"}</td>
                    <td className="mono">{p.延占秒 ?? "—"}</td>
                    <td className="mono">{p.并喂次数 ?? "—"}</td>
                    <td className="mono">{p.自洽 == null ? "—" : p.自洽 ? "✓" : "✗"}</td>
                    <td>{p.再喂去向}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="panel">
            <h3>双拍投影</h3>
            <div className="row">
              <select value={boardId ?? ""} onChange={(e) => pick(Number(e.target.value))}>
                {data.板卡投影?.map((b) => (
                  <option key={b.id} value={b.id}>
                    #{b.id} {b.name}
                  </option>
                ))}
              </select>
            </div>
            {dual?.双拍投影 ? (
              <>
                <p className="sub" style={{ margin: "8px 0" }}>
                  {dual.双拍投影.口径结论}（自洽：{dual.双拍投影.自洽 ? "✓" : "✗"}）
                </p>
                <table>
                  <thead>
                    <tr>
                      <th>拍ID</th>
                      <th>类别</th>
                      <th>世代</th>
                      <th>来源</th>
                      <th>延占s</th>
                      <th>时间</th>
                    </tr>
                  </thead>
                  <tbody>
                    {dual.双拍投影.拍流水.map((t) => (
                      <tr key={t.id}>
                        <td className="mono">{t.id}</td>
                        <td>{t.kind}</td>
                        <td className="mono">{t.generation}</td>
                        <td>{t.source}</td>
                        <td className="mono">{t.extend_sec}</td>
                        <td className="mono">{t.at}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </>
            ) : (
              <p className="sub">该板尚无占用记录。</p>
            )}
          </div>
          <div className="panel">
            <h3>板卡投影</h3>
            <table>
              <thead>
                <tr>
                  <th>ID</th>
                  <th>名称</th>
                  <th>闩态</th>
                  <th>世代</th>
                  <th>最后喂狗</th>
                </tr>
              </thead>
              <tbody>
                {data.板卡投影?.map((b) => (
                  <tr key={b.id}>
                    <td className="mono">{b.id}</td>
                    <td>{b.name}</td>
                    <td>
                      <span className={`tag ${b.latch_state === "开闩" ? "open" : "tripped"}`}>{b.latch_state}</span>
                    </td>
                    <td className="mono">{b.feed_generation}</td>
                    <td className="mono">{b.last_feed_at}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="panel">
            <h3>待补漏喂 · {data.待补漏喂?.length || 0}</h3>
            <table>
              <thead>
                <tr>
                  <th>ID</th>
                  <th>板</th>
                  <th>详情</th>
                </tr>
              </thead>
              <tbody>
                {(data.待补漏喂 || []).map((m) => (
                  <tr key={m.id}>
                    <td className="mono">{m.id}</td>
                    <td className="mono">{m.board_id}</td>
                    <td>{m.detail}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="panel">
            <h3>开窗投影 · {data.开窗投影?.length || 0}</h3>
            <pre className="mono" style={{ whiteSpace: "pre-wrap", color: "#cbb79a", margin: 0 }}>
              {JSON.stringify(data.开窗投影 || [], null, 2)}
            </pre>
          </div>
        </>
      )}
    </div>
  );
}
