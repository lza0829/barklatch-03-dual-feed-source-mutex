from __future__ import annotations
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from app.db import db
from app.services import feedlock
from app.services.common import emit, now_iso, row_to_dict, rows_to_list

router = APIRouter(tags=["板卡册"])


class BoardIn(BaseModel):
    name: str = Field(min_length=1)
    timeout_sec: int = Field(default=8, ge=1, le=120)
    note: str = ""


class TimeoutIn(BaseModel):
    timeout_sec: int = Field(ge=1, le=120)


@router.get("/板卡")
def list_boards():
    """板卡册：世代列与占用列同屏协同。占用为读侧重放投影，不落库。"""
    now = now_iso()
    with db() as conn:
        rows = conn.execute("SELECT * FROM boards ORDER BY id").fetchall()
        out = []
        for b in rows:
            d = dict(b)
            hold = conn.execute(
                "SELECT * FROM feed_holds WHERE board_id=? AND status='未收口' ORDER BY id DESC LIMIT 1",
                (b["id"],),
            ).fetchone()
            d["占用"] = feedlock.hold_projection(hold, now) if hold else None
            out.append(d)
        return out


@router.post("/板卡")
def create_board(body: BoardIn):
    with db() as conn:
        cur = conn.execute(
            "INSERT INTO boards(name, timeout_sec, latch_state, feed_generation, last_feed_at, note) VALUES (?,?,?,?,?,?)",
            (body.name, body.timeout_sec, "开闩", 1, now_iso(), body.note),
        )
        bid = cur.lastrowid
        emit(conn, "板卡登记", f"板#{bid} {body.name}", str(bid))
        return row_to_dict(conn.execute("SELECT * FROM boards WHERE id=?", (bid,)).fetchone())


@router.post("/板卡/{board_id}/改超时")
def change_timeout(board_id: int, body: TimeoutIn):
    """改超时只影响后续开喂的基础租约与并喂的默认延占；
    在册占用的 base_lease_sec 是开喂时的快照，不回写 —— 并喂中途改超时不脏代。"""
    with db() as conn:
        b = conn.execute("SELECT * FROM boards WHERE id=?", (board_id,)).fetchone()
        if not b:
            raise HTTPException(404, "板不存在")
        conn.execute("UPDATE boards SET timeout_sec=? WHERE id=?", (body.timeout_sec, board_id))
        emit(
            conn,
            "改超时",
            f"板#{board_id} 超时 {b['timeout_sec']}s→{body.timeout_sec}s（不回写在册占用）",
            str(board_id),
        )
        return row_to_dict(conn.execute("SELECT * FROM boards WHERE id=?", (board_id,)).fetchone())


@router.post("/板卡/{board_id}/撤册")
def retire_board(board_id: int):
    with db() as conn:
        b = conn.execute("SELECT * FROM boards WHERE id=?", (board_id,)).fetchone()
        if not b:
            raise HTTPException(404, "板不存在")
        open_miss = conn.execute(
            "SELECT COUNT(*) AS c FROM miss_ledgers WHERE board_id=? AND status='待补'",
            (board_id,),
        ).fetchone()["c"]
        open_win = conn.execute(
            "SELECT COUNT(*) AS c FROM reset_windows WHERE board_id=? AND status='开窗'",
            (board_id,),
        ).fetchone()["c"]
        open_hold = conn.execute(
            "SELECT COUNT(*) AS c FROM feed_holds WHERE board_id=? AND status='未收口'",
            (board_id,),
        ).fetchone()["c"]
        if open_miss or open_win or open_hold:
            raise HTTPException(409, "有未收口漏喂、复位窗或喂狗占用，拒撤")
        conn.execute("DELETE FROM boards WHERE id=?", (board_id,))
        emit(conn, "板卡撤册", f"板#{board_id} 已撤", str(board_id))
        return {"ok": True, "id": board_id}
