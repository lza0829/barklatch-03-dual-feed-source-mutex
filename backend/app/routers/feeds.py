from __future__ import annotations
from typing import Literal
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from app.db import db
from app.services import feedlock
from app.services.common import now_iso, row_to_dict, rows_to_list

router = APIRouter(tags=["喂狗节拍"])


class FeedIn(BaseModel):
    board_id: int
    source: str = Field(default="人工")
    extend_sec: int | None = Field(default=None, description="仅并喂生效的延占秒数；开喂带上即拒")


class SettleIn(BaseModel):
    board_id: int
    outcome: Literal["成", "败"] = "成"
    reason: str = ""


def _get_board(conn, board_id: int):
    b = conn.execute("SELECT * FROM boards WHERE id=?", (board_id,)).fetchone()
    if not b:
        raise HTTPException(404, "板不存在")
    return b


@router.get("/节拍")
def list_ticks(board_id: int | None = None):
    with db() as conn:
        if board_id is None:
            rows = conn.execute(
                "SELECT * FROM feed_ticks ORDER BY id DESC LIMIT 80"
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM feed_ticks WHERE board_id=? ORDER BY id DESC LIMIT 80",
                (board_id,),
            ).fetchall()
        return rows_to_list(rows)


@router.get("/占用")
def list_holds(board_id: int | None = None):
    """占用流水（两路流水之一）：每行带读侧重放后的有效状态，便于与拍流水对读。"""
    now = now_iso()
    with db() as conn:
        if board_id is None:
            rows = conn.execute("SELECT * FROM feed_holds ORDER BY id DESC LIMIT 80").fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM feed_holds WHERE board_id=? ORDER BY id DESC LIMIT 80",
                (board_id,),
            ).fetchall()
        return [feedlock.hold_projection(h, now) for h in rows]


@router.post("/节拍/喂狗")
def feed(body: FeedIn):
    """钉死并喂臂：无活令牌→开喂另起世代；有活令牌→并入同代延占。
    开喂前没有臂选择菜单，口径只有 feedlock.FEED_MUTEX_ARM 一种。"""
    with db(immediate=True) as conn:
        b = _get_board(conn, body.board_id)
        if b["latch_state"] == "已扳闩":
            raise HTTPException(409, "已扳闩，须先走恢复再喂狗")
        return feedlock.feed(conn, b, body.source, body.extend_sec)


@router.post("/节拍/收口")
def settle(body: SettleIn):
    """后拍回执：成→收口；败→整笔回滚到开喂前的世代快照。"""
    with db(immediate=True) as conn:
        b = _get_board(conn, body.board_id)
        return feedlock.settle(conn, b, body.outcome, body.reason)
