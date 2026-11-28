from __future__ import annotations
from datetime import datetime, timezone


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def row_to_dict(row) -> dict:
    return dict(row) if row is not None else {}


def rows_to_list(rows) -> list[dict]:
    return [dict(r) for r in rows]


def emit(conn, kind: str, detail: str, ref: str | None = None) -> None:
    conn.execute(
        "INSERT INTO events(kind, ref, detail, at) VALUES (?, ?, ?, ?)",
        (kind, ref, detail, now_iso()),
    )
