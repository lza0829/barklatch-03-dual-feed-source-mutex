from __future__ import annotations
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.db import db
from app.services.common import emit, now_iso, row_to_dict, rows_to_list

router = APIRouter(tags=["复位闩"])


class TripIn(BaseModel):
    board_id: int
    reason: str = "超时未喂"


def _setting(conn, key: str, default: str) -> str:
    row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


@router.get("/闩事件")
def list_latch_events(board_id: int | None = None):
    with db() as conn:
        if board_id is None:
            rows = conn.execute("SELECT * FROM latch_events ORDER BY id DESC LIMIT 80").fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM latch_events WHERE board_id=? ORDER BY id DESC LIMIT 80",
                (board_id,),
            ).fetchall()
        return rows_to_list(rows)


@router.post("/闩/扳闩")
def trip_latch(body: TripIn):
    with db() as conn:
        b = conn.execute("SELECT * FROM boards WHERE id=?", (body.board_id,)).fetchone()
        if not b:
            raise HTTPException(404, "板不存在")
        if b["latch_state"] == "已扳闩":
            raise HTTPException(409, "已经扳闩")
        now = now_iso()
        gen = b["feed_generation"]
        conn.execute(
            "UPDATE boards SET latch_state='已扳闩' WHERE id=?",
            (body.board_id,),
        )
        # 扳闩即收回活令牌：未收口占用按扳闩收回落库，世代账不留悬空的拍
        retracted = conn.execute(
            "UPDATE feed_holds SET status='已到期', settled_at=?, settle_kind='扳闩收回'"
            " WHERE board_id=? AND status='未收口'",
            (now, body.board_id),
        ).rowcount
        if retracted:
            emit(conn, "占用收回", f"板#{body.board_id} 扳闩收回未收口占用×{retracted}", str(body.board_id))
        cur = conn.execute(
            "INSERT INTO latch_events(board_id, action, generation, at, detail) VALUES (?,?,?,?,?)",
            (body.board_id, "扳闩", gen, now, body.reason),
        )
        win_sec = int(_setting(conn, "reset_window_sec", "20"))
        closes = (datetime.now(timezone.utc) + timedelta(seconds=win_sec)).replace(microsecond=0).isoformat()
        conn.execute(
            "INSERT INTO reset_windows(board_id, status, opened_at, closes_at, forbid_write) VALUES (?,?,?,?,1)",
            (body.board_id, "开窗", now, closes),
        )
        if _setting(conn, "miss_auto_open", "1") == "1":
            conn.execute(
                "INSERT INTO miss_ledgers(board_id, status, opened_at, detail) VALUES (?,?,?,?)",
                (body.board_id, "待补", now, f"扳闩触发漏喂缺口：{body.reason}"),
            )
        emit(conn, "扳闩", f"板#{body.board_id} {body.reason}，开复位窗{win_sec}s", str(cur.lastrowid))
        return {
            "latch": row_to_dict(conn.execute("SELECT * FROM latch_events WHERE id=?", (cur.lastrowid,)).fetchone()),
            "board": row_to_dict(conn.execute("SELECT * FROM boards WHERE id=?", (body.board_id,)).fetchone()),
        }


@router.post("/闩/恢复")
def recover_latch(body: TripIn):
    with db() as conn:
        b = conn.execute("SELECT * FROM boards WHERE id=?", (body.board_id,)).fetchone()
        if not b:
            raise HTTPException(404, "板不存在")
        if b["latch_state"] != "已扳闩":
            raise HTTPException(409, "当前未扳闩")
        now = now_iso()
        new_gen = b["feed_generation"] + 1
        conn.execute(
            "UPDATE boards SET latch_state='开闩', feed_generation=?, last_feed_at=? WHERE id=?",
            (new_gen, now, body.board_id),
        )
        conn.execute(
            "UPDATE reset_windows SET status='关窗', closes_at=? WHERE board_id=? AND status='开窗'",
            (now, body.board_id),
        )
        cur = conn.execute(
            "INSERT INTO latch_events(board_id, action, generation, at, detail) VALUES (?,?,?,?,?)",
            (body.board_id, "恢复", new_gen, now, body.reason or "人工恢复"),
        )
        emit(conn, "恢复", f"板#{body.board_id} 世代→{new_gen}", str(cur.lastrowid))
        return row_to_dict(conn.execute("SELECT * FROM boards WHERE id=?", (body.board_id,)).fetchone())
