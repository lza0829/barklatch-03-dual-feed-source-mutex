from __future__ import annotations
import sqlite3
from contextlib import contextmanager
from app.config import DB_PATH


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


@contextmanager
def db(immediate: bool = False):
    """immediate=True 时进库即取写锁（BEGIN IMMEDIATE），
    喂狗/收口等「先查后写」的拍序靠它串行化，两人同点也不会双开令牌。"""
    conn = connect()
    try:
        if immediate:
            conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS boards (
          id INTEGER PRIMARY KEY,
          name TEXT NOT NULL,
          timeout_sec INTEGER NOT NULL DEFAULT 8,
          latch_state TEXT NOT NULL DEFAULT '开闩',
          feed_generation INTEGER NOT NULL DEFAULT 1,
          last_feed_at TEXT,
          note TEXT
        );
        CREATE TABLE IF NOT EXISTS feed_ticks (
          id INTEGER PRIMARY KEY,
          board_id INTEGER NOT NULL,
          generation INTEGER NOT NULL,
          at TEXT NOT NULL,
          source TEXT NOT NULL DEFAULT '人工',
          hold_id INTEGER,
          kind TEXT NOT NULL DEFAULT '开喂',
          extend_sec INTEGER NOT NULL DEFAULT 0 CHECK (extend_sec >= 0),
          FOREIGN KEY(board_id) REFERENCES boards(id)
        );
        CREATE TABLE IF NOT EXISTS feed_holds (
          id INTEGER PRIMARY KEY,
          board_id INTEGER NOT NULL,
          generation INTEGER NOT NULL,
          source TEXT NOT NULL,
          opened_at TEXT NOT NULL,
          base_lease_sec INTEGER NOT NULL CHECK (base_lease_sec > 0),
          extended_sec INTEGER NOT NULL DEFAULT 0 CHECK (extended_sec >= 0 AND extended_sec <= 600),
          merge_count INTEGER NOT NULL DEFAULT 0 CHECK (merge_count >= 0),
          lease_until TEXT NOT NULL,
          status TEXT NOT NULL DEFAULT '未收口'
            CHECK (status IN ('未收口','已收口','已回滚','已到期')),
          settled_at TEXT,
          settle_kind TEXT,
          note TEXT,
          FOREIGN KEY(board_id) REFERENCES boards(id)
        );
        -- 世代令牌：一板至多一枚未收口占用（活令牌唯一兜底）
        CREATE UNIQUE INDEX IF NOT EXISTS idx_feed_holds_live
          ON feed_holds(board_id) WHERE status='未收口';
        CREATE TABLE IF NOT EXISTS latch_events (
          id INTEGER PRIMARY KEY,
          board_id INTEGER NOT NULL,
          action TEXT NOT NULL,
          generation INTEGER NOT NULL,
          at TEXT NOT NULL,
          detail TEXT,
          FOREIGN KEY(board_id) REFERENCES boards(id)
        );
        CREATE TABLE IF NOT EXISTS reset_windows (
          id INTEGER PRIMARY KEY,
          board_id INTEGER NOT NULL,
          status TEXT NOT NULL,
          opened_at TEXT NOT NULL,
          closes_at TEXT,
          forbid_write INTEGER NOT NULL DEFAULT 1,
          FOREIGN KEY(board_id) REFERENCES boards(id)
        );
        CREATE TABLE IF NOT EXISTS write_attempts (
          id INTEGER PRIMARY KEY,
          board_id INTEGER NOT NULL,
          payload TEXT NOT NULL,
          result TEXT NOT NULL,
          at TEXT NOT NULL,
          note TEXT,
          FOREIGN KEY(board_id) REFERENCES boards(id)
        );
        CREATE TABLE IF NOT EXISTS miss_ledgers (
          id INTEGER PRIMARY KEY,
          board_id INTEGER NOT NULL,
          status TEXT NOT NULL,
          opened_at TEXT NOT NULL,
          closed_at TEXT,
          detail TEXT NOT NULL,
          FOREIGN KEY(board_id) REFERENCES boards(id)
        );
        CREATE TABLE IF NOT EXISTS events (
          id INTEGER PRIMARY KEY,
          kind TEXT NOT NULL,
          ref TEXT,
          detail TEXT NOT NULL,
          at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS settings (
          key TEXT PRIMARY KEY,
          value TEXT NOT NULL
        );
        """
    )
    _migrate(conn)


def _migrate(conn: sqlite3.Connection) -> None:
    """老库就地升级：补节拍新列、补并喂板规默认值。幂等。"""
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(feed_ticks)")}
    if "hold_id" not in cols:
        conn.execute("ALTER TABLE feed_ticks ADD COLUMN hold_id INTEGER")
    if "kind" not in cols:
        conn.execute("ALTER TABLE feed_ticks ADD COLUMN kind TEXT NOT NULL DEFAULT '开喂'")
    if "extend_sec" not in cols:
        conn.execute("ALTER TABLE feed_ticks ADD COLUMN extend_sec INTEGER NOT NULL DEFAULT 0")
    conn.execute(
        "INSERT OR IGNORE INTO settings(key, value) VALUES ('merge_max_extend_sec', '300')"
    )
