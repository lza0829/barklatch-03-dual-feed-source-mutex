from __future__ import annotations
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from app.db import db
from app.services.common import emit, now_iso, row_to_dict, rows_to_list

router = APIRouter(tags=["板卡册"])


class BoardIn(BaseModel):
    name: str = Field(min_length=1)
    timeout_sec: int = Field(default=8, ge=1, le=120)
    note: str = ""


@router.get("/板卡")
def list_boards():
    with db() as conn:
        return rows_to_list(conn.execute("SELECT * FROM boards ORDER BY id").fetchall())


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
        if open_miss or open_win:
            raise HTTPException(409, "有未收口漏喂或复位窗，拒撤")
        conn.execute("DELETE FROM boards WHERE id=?", (board_id,))
        emit(conn, "板卡撤册", f"板#{board_id} 已撤", str(board_id))
        return {"ok": True, "id": board_id}
