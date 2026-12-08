"""Read and write queries. All timestamps are naive local time strings."""

import sqlite3
from typing import Any


def get_machines(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT id, name, floor, has_telemetry FROM machines ORDER BY id")
    return [dict(r) | {"has_telemetry": bool(r["has_telemetry"])} for r in rows]


def get_machine(conn: sqlite3.Connection, machine_id: int) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT id, name, floor, has_telemetry FROM machines WHERE id = ?", (machine_id,)
    ).fetchone()
    if row is None:
        return None
    return dict(row) | {"has_telemetry": bool(row["has_telemetry"])}


def get_drink_types(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT id, name, label FROM drink_types ORDER BY id")
    return [dict(r) for r in rows]


def drink_type_exists(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute("SELECT 1 FROM drink_types WHERE name = ?", (name,)).fetchone()
    return row is not None


def insert_brew(
    conn: sqlite3.Connection,
    machine_id: int,
    drink_type: str,
    timestamp: str,
    duration_s: float,
    temp_c: float,
    source: str,
) -> int:
    cur = conn.execute(
        """
        INSERT INTO brew_events (machine_id, drink_type, timestamp, duration_s, temp_c, source)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (machine_id, drink_type, timestamp, duration_s, temp_c, source),
    )
    return cur.lastrowid


def insert_maintenance(
    conn: sqlite3.Connection,
    machine_id: int,
    type: str,
    timestamp: str,
    note: str | None = None,
    error_code: str | None = None,
) -> int:
    cur = conn.execute(
        """
        INSERT INTO maintenance_events (machine_id, type, timestamp, note, error_code)
        VALUES (?, ?, ?, ?, ?)
        """,
        (machine_id, type, timestamp, note, error_code),
    )
    return cur.lastrowid


def _range_clauses(
    column: str, start: str | None, end: str | None
) -> tuple[list[str], list[str]]:
    """SQL conditions + params restricting `column` to start..end (YYYY-MM-DD, inclusive).

    Timestamps are 'YYYY-MM-DD HH:MM:SS' text, so plain string comparison is
    correct and keeps the timestamp index usable. The end day is included by
    comparing against the *next* day, exclusive.
    """
    clauses: list[str] = []
    params: list[str] = []
    if start:
        clauses.append(f"{column} >= ?")
        params.append(start)
    if end:
        clauses.append(f"{column} < date(?, '+1 day')")
        params.append(end)
    return clauses, params


def get_stats(
    conn: sqlite3.Connection, start: str | None = None, end: str | None = None
) -> dict[str, Any]:
    """Dashboard numbers: totals, per-drink, per-day. start/end optional, inclusive."""
    clauses, params = _range_clauses("timestamp", start, end)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    total = conn.execute(
        f"SELECT COUNT(*) AS n FROM brew_events {where}", params
    ).fetchone()["n"]

    # The range goes in the JOIN's ON clause (not WHERE) so drinks with no
    # brews in the range still appear with count 0.
    join_clauses, join_params = _range_clauses("be.timestamp", start, end)
    join_extra = "".join(f" AND {c}" for c in join_clauses)
    per_drink = [
        dict(r)
        for r in conn.execute(
            f"""
            SELECT dt.name, dt.label, COUNT(be.id) AS count
            FROM drink_types dt
            LEFT JOIN brew_events be ON be.drink_type = dt.name{join_extra}
            GROUP BY dt.id
            ORDER BY dt.id
            """,
            join_params,
        )
    ]
    per_day = [
        dict(r)
        for r in conn.execute(
            f"""
            SELECT DATE(timestamp) AS day, COUNT(*) AS count
            FROM brew_events
            {where}
            GROUP BY DATE(timestamp)
            ORDER BY day
            """,
            params,
        )
    ]
    return {"total_brews": total, "per_drink": per_drink, "per_day": per_day}


def get_machine_health(
    conn: sqlite3.Connection,
    machine_id: int,
    start: str | None = None,
    end: str | None = None,
) -> dict[str, Any] | None:
    """Machine card: brew activity plus maintenance history.

    start/end (YYYY-MM-DD, inclusive) restrict only brew_count and the specialty;
    last_brew, maintenance and errors describe current state and stay unfiltered.
    """
    machine = get_machine(conn, machine_id)
    if machine is None:
        return None
    last_brew = conn.execute(
        "SELECT MAX(timestamp) AS last_brew FROM brew_events WHERE machine_id = ?",
        (machine_id,),
    ).fetchone()["last_brew"]
    count_clauses, count_params = _range_clauses("timestamp", start, end)
    count_extra = "".join(f" AND {c}" for c in count_clauses)
    brew_count = conn.execute(
        f"SELECT COUNT(*) AS n FROM brew_events WHERE machine_id = ?{count_extra}",
        [machine_id, *count_params],
    ).fetchone()["n"]
    # Specialty = most-brewed drink; ties break on drink key alphabetically.
    top_clauses, top_params = _range_clauses("be.timestamp", start, end)
    top_extra = "".join(f" AND {c}" for c in top_clauses)
    top_drink = conn.execute(
        f"""
        SELECT dt.label, COUNT(*) AS n
        FROM brew_events be
        JOIN drink_types dt ON dt.name = be.drink_type
        WHERE be.machine_id = ?{top_extra}
        GROUP BY dt.id
        ORDER BY COUNT(*) DESC, dt.name
        LIMIT 1
        """,
        [machine_id, *top_params],
    ).fetchone()
    last_maintenance = conn.execute(
        """
        SELECT type, timestamp, note, error_code
        FROM maintenance_events
        WHERE machine_id = ? AND type != 'error'
        ORDER BY timestamp DESC LIMIT 1
        """,
        (machine_id,),
    ).fetchone()
    since_maintenance = None
    if last_maintenance:
        # datetime() normalises 'T' vs ' ' separators before comparing.
        since_maintenance = conn.execute(
            """
            SELECT COUNT(*) AS n FROM brew_events
            WHERE machine_id = ? AND datetime(timestamp) > datetime(?)
            """,
            (machine_id, last_maintenance["timestamp"]),
        ).fetchone()["n"]
    recent_errors = [
        dict(r)
        for r in conn.execute(
            """
            SELECT timestamp, error_code, note
            FROM maintenance_events
            WHERE machine_id = ? AND type = 'error'
            ORDER BY timestamp DESC LIMIT 5
            """,
            (machine_id,),
        )
    ]
    return machine | {
        "brew_count": brew_count,
        "last_brew": last_brew,
        "specialty": top_drink["label"] if top_drink else None,
        "specialty_count": top_drink["n"] if top_drink else 0,
        "brews_since_maintenance": since_maintenance,
        "last_maintenance": dict(last_maintenance) if last_maintenance else None,
        "recent_errors": recent_errors,
    }
