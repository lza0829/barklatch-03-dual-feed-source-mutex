"""世代令牌锁：同板双源喂狗互斥。

钉死一臂：并喂臂。全仓只有这一种口径，代码不实现硬锁臂、不提供任何切换开关
（板规里写 feed_mutex_arm 之类的键一律无效）。被否的硬锁臂口径与其夹具结论
完整记录在 docs/feed-mutex.md 的争用矩阵里，两臂不得混站。

并喂臂口径：
- 一板同一时刻只有一枚活令牌（未收口且租约未到的占用），世代同一时刻只前进一格。
- 无活令牌 → 开喂：占用入账 + 节拍入账 + 世代前进一格，三者同事务同成同败；
  失败整笔回滚到开喂前的世代快照。
- 有活令牌 → 并喂：后拍并入先拍同代延占，不另起世代；延占秒数逐笔入账可对读，
  占用至 = 开拍时刻 + 基础租约 + 累计延占（不变式，读侧可核）。
- 回执败 → 整笔回滚：占用转已回滚，世代快照还原，后拍可立刻重占该世代。
- 租约到期 → 读侧重放为「已到期收回」（投影收回），写路径落库为已到期。
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException

from app.services.common import emit, now_iso

# 钉死的互斥臂。改这里等于换架构，必须连 docs/feed-mutex.md 与全部争用测试一起换。
FEED_MUTEX_ARM = "并喂"

# 占用状态（落库）
ST_OPEN = "未收口"
ST_SETTLED = "已收口"
ST_ROLLED_BACK = "已回滚"
ST_EXPIRED = "已到期"

# 读侧重放出来的投影状态（不落库）
PROJ_EXPIRED = "已到期收回"

# 单次并喂延占上限的默认秒数（板规 merge_max_extend_sec 可改，只影响后续并喂）
DEFAULT_MERGE_MAX_EXTEND_SEC = 300
# 累计延占硬顶，与 feed_holds.extended_sec 的 CHECK 一致。
# 越顶即半截并喂：整笔回滚，不留脏代。
CUM_EXTEND_CAP_SEC = 600


def _parse(ts: str) -> datetime:
    return datetime.fromisoformat(ts)


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat()


def _conflict(detail: dict) -> HTTPException:
    """结构化 409：不许用「忙」一句话糊弄，必须带出口径、占用与处置。"""
    return HTTPException(status_code=409, detail={"口径": FEED_MUTEX_ARM, **detail})


def merge_max_extend_sec(conn) -> int:
    row = conn.execute("SELECT value FROM settings WHERE key='merge_max_extend_sec'").fetchone()
    try:
        return int(row["value"]) if row else DEFAULT_MERGE_MAX_EXTEND_SEC
    except (TypeError, ValueError):
        return DEFAULT_MERGE_MAX_EXTEND_SEC


def get_live_hold(conn, board_id: int, now: str):
    """活令牌：未收口且占用至未过。到期的未收口占用不算活令牌。"""
    return conn.execute(
        "SELECT * FROM feed_holds WHERE board_id=? AND status=? AND lease_until > ?"
        " ORDER BY id DESC LIMIT 1",
        (board_id, ST_OPEN, now),
    ).fetchone()


def replay_status(hold, now: str) -> str:
    """读侧重放口径：未收口但占用至已过 → 投影收回。只重放，不落库。"""
    if hold["status"] == ST_OPEN and hold["lease_until"] <= now:
        return PROJ_EXPIRED
    return hold["status"]


def hold_projection(hold, now: str) -> dict:
    """占用投影：按钉死口径重放，并核自洽不变式（占用至 = 开拍 + 基础 + 累计延占）。"""
    d = dict(hold)
    expect_lease = _iso(_parse(d["opened_at"]) + timedelta(seconds=d["base_lease_sec"] + d["extended_sec"]))
    d["有效状态"] = replay_status(hold, now)
    d["剩余秒"] = (
        max(0, int((_parse(d["lease_until"]) - _parse(now)).total_seconds()))
        if d["有效状态"] == ST_OPEN
        else 0
    )
    d["自洽"] = expect_lease == d["lease_until"]
    return d


def settle_expired_holds(conn, board_id: int, now: str) -> list[int]:
    """写路径把到期未收口的占用落库为已到期（投影收回入账），返回被收回的占用 id。"""
    rows = conn.execute(
        "SELECT * FROM feed_holds WHERE board_id=? AND status=? AND lease_until <= ?",
        (board_id, ST_OPEN, now),
    ).fetchall()
    ids = []
    for h in rows:
        conn.execute(
            "UPDATE feed_holds SET status=?, settled_at=?, settle_kind='到期收回' WHERE id=?",
            (ST_EXPIRED, now, h["id"]),
        )
        emit(conn, "占用收回", f"板#{board_id} 占用#{h['id']} 世代{h['generation']} 租约到期，投影收回", str(h["id"]))
        ids.append(h["id"])
    return ids


def feed(conn, board, source: str, extend_sec: int | None) -> dict:
    """并喂臂唯一喂狗入口：无活令牌开喂、有活令牌并喂。调用方须持有写事务。"""
    now = now_iso()
    board_id = board["id"]
    settle_expired_holds(conn, board_id, now)
    hold = get_live_hold(conn, board_id, now)

    if hold is None:
        # ---- 开喂：占用 + 节拍 + 世代推进，同事务同成同败 ----
        if extend_sec is not None:
            raise _conflict({
                "错误": "开喂不接受延占秒数",
                "说明": "当前无未收口占用，extend_sec 无处入账；并喂字段与延占秒数必须自洽",
                "板": board_id,
            })
        gen = board["feed_generation"]
        base = board["timeout_sec"]
        lease_until = _iso(_parse(now) + timedelta(seconds=base))
        try:
            cur = conn.execute(
                "INSERT INTO feed_holds(board_id, generation, source, opened_at, base_lease_sec,"
                " extended_sec, merge_count, lease_until, status)"
                " VALUES (?,?,?,?,?,0,0,?,?)",
                (board_id, gen, source, now, base, lease_until, ST_OPEN),
            )
        except sqlite3.IntegrityError:
            # 唯一活令牌索引兜底：并发下绝不允许一板两枚活令牌
            raise _conflict({
                "错误": "世代令牌冲突",
                "说明": "同板已存在未收口占用，本笔整笔失败，不涨代、不改先拍",
                "板": board_id,
            })
        hold_id = cur.lastrowid
        tick = conn.execute(
            "INSERT INTO feed_ticks(board_id, generation, at, source, hold_id, kind, extend_sec)"
            " VALUES (?,?,?,?,?,'开喂',0)",
            (board_id, gen, now, source, hold_id),
        )
        conn.execute(
            "UPDATE boards SET feed_generation=?, last_feed_at=? WHERE id=?",
            (gen + 1, now, board_id),
        )
        emit(conn, "开喂", f"板#{board_id} 世代{gen} 来源{source} 占用#{hold_id} 租约{base}s", str(tick.lastrowid))
        return {
            "口径": FEED_MUTEX_ARM,
            "结果": "开喂",
            "世代": gen,
            "占用": dict(conn.execute("SELECT * FROM feed_holds WHERE id=?", (hold_id,)).fetchone()),
            "节拍": dict(conn.execute("SELECT * FROM feed_ticks WHERE id=?", (tick.lastrowid,)).fetchone()),
        }

    # ---- 并喂：后拍并入先拍同代延占，不另起世代 ----
    max_ext = merge_max_extend_sec(conn)
    x = extend_sec if extend_sec is not None else board["timeout_sec"]
    if not 1 <= x <= max_ext:
        raise _conflict({
            "错误": "延占秒数越界",
            "说明": f"单次并喂延占须在 1..{max_ext}s 之间（板规 merge_max_extend_sec）",
            "板": board_id,
            "占用": hold["id"],
            "欲延占": x,
        })
    new_extended = hold["extended_sec"] + x
    # 占用至由不变式重算：开拍 + 基础租约 + 累计延占，绝不做不可核的增量累加
    new_lease = _iso(_parse(hold["opened_at"]) + timedelta(seconds=hold["base_lease_sec"] + new_extended))
    try:
        # 先记拍后延占：若延占越顶半截失败，事务回滚连拍一起抹掉，不留脏代
        tick = conn.execute(
            "INSERT INTO feed_ticks(board_id, generation, at, source, hold_id, kind, extend_sec)"
            " VALUES (?,?,?,?,?,'并喂',?)",
            (board_id, hold["generation"], now, source, hold["id"], x),
        )
        conn.execute(
            "UPDATE feed_holds SET extended_sec=?, merge_count=merge_count+1, lease_until=? WHERE id=?",
            (new_extended, new_lease, hold["id"]),
        )
    except sqlite3.IntegrityError:
        raise _conflict({
            "错误": "延占越顶，半截并喂已整笔回滚",
            "说明": "后拍与世代推进同成同败：本笔不留拍、不留脏代，先拍原样",
            "板": board_id,
            "占用": hold["id"],
            "已延占": hold["extended_sec"],
            "欲延占": x,
            "累计硬顶": CUM_EXTEND_CAP_SEC,
        })
    conn.execute("UPDATE boards SET last_feed_at=? WHERE id=?", (now, board_id))
    emit(
        conn,
        "并喂延占",
        f"板#{board_id} 占用#{hold['id']} 世代{hold['generation']} 来源{source} 延占{x}s 累计{new_extended}s",
        str(tick.lastrowid),
    )
    return {
        "口径": FEED_MUTEX_ARM,
        "结果": "并喂",
        "世代": hold["generation"],
        "延占秒": x,
        "累计延占": new_extended,
        "占用": dict(conn.execute("SELECT * FROM feed_holds WHERE id=?", (hold["id"],)).fetchone()),
        "节拍": dict(conn.execute("SELECT * FROM feed_ticks WHERE id=?", (tick.lastrowid,)).fetchone()),
    }


def settle(conn, board, outcome: str, reason: str) -> dict:
    """后拍回执：成 → 收口；败 → 整笔回滚到开喂前的世代快照。调用方须持有写事务。"""
    now = now_iso()
    board_id = board["id"]
    settle_expired_holds(conn, board_id, now)
    hold = conn.execute(
        "SELECT * FROM feed_holds WHERE board_id=? AND status=? ORDER BY id DESC LIMIT 1",
        (board_id, ST_OPEN),
    ).fetchone()
    if hold is None:
        raise _conflict({
            "错误": "无未收口占用",
            "说明": "没有可收口的活令牌；到期占用已按投影收回落库",
            "板": board_id,
        })
    if outcome == "成":
        conn.execute(
            "UPDATE feed_holds SET status=?, settled_at=?, settle_kind='手动收口', note=? WHERE id=?",
            (ST_SETTLED, now, reason or None, hold["id"]),
        )
        emit(conn, "收口", f"板#{board_id} 占用#{hold['id']} 世代{hold['generation']} 回执成，收口", str(hold["id"]))
        result = "已收口"
    else:
        # 回执败 → 同成同败的另一半：世代快照必须还原到开喂前
        if board["feed_generation"] != hold["generation"] + 1:
            raise _conflict({
                "错误": "世代快照不符，拒回滚",
                "说明": "板世代与占用世代对不上，强滚会抹掉别的拍；先对读核账",
                "板": board_id,
                "占用": hold["id"],
                "占用世代": hold["generation"],
                "板世代": board["feed_generation"],
            })
        conn.execute(
            "UPDATE feed_holds SET status=?, settled_at=?, settle_kind='回执失败', note=? WHERE id=?",
            (ST_ROLLED_BACK, now, reason or None, hold["id"]),
        )
        conn.execute("UPDATE boards SET feed_generation=? WHERE id=?", (hold["generation"], board_id))
        emit(
            conn,
            "喂狗回滚",
            f"板#{board_id} 占用#{hold['id']} 世代{hold['generation']} 回执败，世代快照还原为{hold['generation']}",
            str(hold["id"]),
        )
        result = "已回滚"
    return {
        "口径": FEED_MUTEX_ARM,
        "结果": result,
        "占用": dict(conn.execute("SELECT * FROM feed_holds WHERE id=?", (hold["id"],)).fetchone()),
        "板": dict(conn.execute("SELECT * FROM boards WHERE id=?", (board_id,)).fetchone()),
    }
