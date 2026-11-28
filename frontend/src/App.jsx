import React from "react";
import { NavLink, Route, Routes } from "react-router-dom";
import Boards from "./pages/Boards";
import Feeds from "./pages/Feeds";
import Latch from "./pages/Latch";
import Windows from "./pages/Windows";
import Writes from "./pages/Writes";
import Miss from "./pages/Miss";
import Align from "./pages/Align";
import Rules from "./pages/Rules";

const links = [
  ["/", "板卡册"],
  ["/feeds", "喂狗节拍"],
  ["/latch", "复位闩"],
  ["/windows", "复位窗"],
  ["/writes", "业务写口"],
  ["/miss", "漏喂台账"],
  ["/align", "对读屏"],
  ["/rules", "板规"],
];

export default function App() {
  return (
    <div className="layout">
      <aside className="rail">
        <div className="brand-block">
          <div className="brand">喂狗闩</div>
          <div className="brand-en">barklatch</div>
          <p className="brand-line">按时喂狗，超时扳闩，复位窗里业务写要能说清。</p>
        </div>
        <nav className="side-nav">
          {links.map(([to, label]) => (
            <NavLink key={to} to={to} end={to === "/"} className={({ isActive }) => (isActive ? "active" : "")}>
              {label}
            </NavLink>
          ))}
        </nav>
      </aside>
      <main className="stage">
        <Routes>
          <Route path="/" element={<Boards />} />
          <Route path="/feeds" element={<Feeds />} />
          <Route path="/latch" element={<Latch />} />
          <Route path="/windows" element={<Windows />} />
          <Route path="/writes" element={<Writes />} />
          <Route path="/miss" element={<Miss />} />
          <Route path="/align" element={<Align />} />
          <Route path="/rules" element={<Rules />} />
        </Routes>
      </main>
    </div>
  );
}
