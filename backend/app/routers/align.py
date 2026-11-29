from __future__ import annotations
from fastapi import APIRouter
from app.db import db
from app.services import feedlock
from app.services.common import now_iso, row_to_dict, rows_to_list

router = APIRouter(tags=["对读屏"])


def _occupancy_projection(conn, boards, now: str) -> list[dict]:
    """占用投影：逐板按钉死口径重放。板内还能不能再喂、再喂去哪，看这里。"""
    holds = conn.execute("SELECT * FROM feed_holds WHERE status='未收口' ORDER BY id DESC").fetchall()
    latest_open = {}
    for h in holds:
        latest_open.setdefault(h["board_id"], h)
    proj = []
    for b in boards:
        h = latest_open.get(b["id"])
        if not h:
            proj.append({"板": b["id"], "名称": b["name"], "状态": "无占用", "再喂去向": "开新拍", "口径": feedlock.FEED_MUTEX_ARM})
            continue
        p = feedlock.hold_projection(h, now)
        proj.append({
            "板": b["id"],
            "名称": b["name"],
            "状态": p["有效状态"],
            "世代": p["generation"],
            "来源": p["source"],
            "开拍": p["opened_at"],
            "占用至": p["lease_until"],
            "剩余秒": p["剩余秒"],
            "延占秒": p["extended_sec"],
            "并喂次数": p["merge_count"],
            "自洽": p["自洽"],
            # 并喂臂口径：活令牌在册 → 再喂并入同代；令牌收回 → 再喂开新拍
            "再喂去向": "并入同代" if p["有效状态"] == feedlock.ST_OPEN else "开新拍",
            "口径": feedlock.FEED_MUTEX_ARM,
        })
    return proj


def _dual_beat_projection(conn, board_id: int, now: str):
    """双拍投影：最近一笔占用连同它的全部拍流水一起投影，世代只许计一代。"""
    hold = conn.execute(
        "SELECT * FROM feed_holds WHERE board_id=? ORDER BY id DESC LIMIT 1",
        (board_id,),
    ).fetchone()
    if not hold:
        return None
    ticks = rows_to_list(
        conn.execute("SELECT * FROM feed_ticks WHERE hold_id=? ORDER BY id", (hold["id"],)).fetchall()
    )
    p = feedlock.hold_projection(hold, now)
    merge_ticks = [t for t in ticks if t["kind"] == "并喂"]
    ext_sum = sum(t["extend_sec"] for t in merge_ticks)
    consistent = (
        p["自洽"]
        and ext_sum == hold["extended_sec"]
        and len(merge_ticks) == hold["merge_count"]
    )
    if hold["status"] == feedlock.ST_ROLLED_BACK:
        verdict = "已回滚：世代快照已还原，本占用连同其并喂不计入投影"
    elif hold["status"] == feedlock.ST_EXPIRED or p["有效状态"] == feedlock.PROJ_EXPIRED:
        verdict = "已到期收回：投影收回，再喂开新拍"
    elif merge_ticks:
        verdict = f"并喂延占同代：{len(merge_ticks)}笔并喂共延{hold['extended_sec']}s，世代未另起，不计双成"
    else:
        verdict = "单拍在册，未并喂"
    return {
        "占用": p,
        "拍流水": ticks,
        "自洽": consistent,
        "口径": feedlock.FEED_MUTEX_ARM,
        "口径结论": verdict,
    }


@router.get("/对读")
def align_snapshot():
    now = now_iso()
    with db() as conn:
        boards = rows_to_list(conn.execute("SELECT * FROM boards ORDER BY id").fetchall())
        open_windows = rows_to_list(
            conn.execute("SELECT * FROM reset_windows WHERE status='开窗' ORDER BY id").fetchall()
        )
        open_miss = rows_to_list(
            conn.execute("SELECT * FROM miss_ledgers WHERE status='待补' ORDER BY id").fetchall()
        )
        recent_feeds = rows_to_list(
            conn.execute("SELECT * FROM feed_ticks ORDER BY id DESC LIMIT 12").fetchall()
        )
        recent_writes = rows_to_list(
            conn.execute("SELECT * FROM write_attempts ORDER BY id DESC LIMIT 12").fetchall()
        )
        return {
            "口径": feedlock.FEED_MUTEX_ARM,
            "板卡投影": boards,
            "占用投影": _occupancy_projection(conn, boards, now),
            "开窗投影": open_windows,
            "待补漏喂": open_miss,
            "近节拍": recent_feeds,
            "近写口": recent_writes,
        }


@router.get("/对读/板/{board_id}")
def align_board(board_id: int):
    now = now_iso()
    with db() as conn:
        board = row_to_dict(conn.execute("SELECT * FROM boards WHERE id=?", (board_id,)).fetchone())
        win = row_to_dict(
            conn.execute(
                "SELECT * FROM reset_windows WHERE board_id=? ORDER BY id DESC LIMIT 1",
                (board_id,),
            ).fetchone()
        )
        miss = row_to_dict(
            conn.execute(
                "SELECT * FROM miss_ledgers WHERE board_id=? ORDER BY id DESC LIMIT 1",
                (board_id,),
            ).fetchone()
        )
        last_feed = row_to_dict(
            conn.execute(
                "SELECT * FROM feed_ticks WHERE board_id=? ORDER BY id DESC LIMIT 1",
                (board_id,),
            ).fetchone()
        )
        dual = _dual_beat_projection(conn, board_id, now)
        return {
            "口径": feedlock.FEED_MUTEX_ARM,
            "板": board,
            "当前占用": dual["占用"] if dual else None,
            "双拍投影": dual,
            "最近复位窗": win,
            "最近漏喂": miss,
            "最近节拍": last_feed,
        }
