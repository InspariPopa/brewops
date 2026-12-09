import pytest

from brewops.db.connection import connect
from brewops.db.queries import (
    get_drink_types,
    get_machine_health,
    get_machines,
    get_stats,
    insert_brew,
    insert_maintenance,
)
from brewops.db.schema import DRINK_TYPES, init_db, reset_db


@pytest.fixture
def conn(tmp_path):
    conn = connect(tmp_path / "test.db")
    init_db(conn)
    yield conn
    conn.close()


def test_init_is_idempotent(conn):
    init_db(conn)
    init_db(conn)
    assert len(get_machines(conn)) == 4
    assert len(get_drink_types(conn)) == len(DRINK_TYPES)


def test_reference_data_seeded(conn):
    machines = {m["name"]: m for m in get_machines(conn)}
    assert "Bertha (3rd floor)" in machines
    assert machines["Old Faithful (2nd floor)"]["has_telemetry"] is False
    drinks = {d["name"] for d in get_drink_types(conn)}
    assert "espresso" in drinks


def test_stats_math(conn):
    insert_brew(conn, 1, "espresso", "2026-06-01 08:00:00", 27.5, 92.0, "csv")
    insert_brew(conn, 1, "espresso", "2026-06-01 09:00:00", 26.0, 91.5, "csv")
    insert_brew(conn, 2, "latte", "2026-06-02 10:00:00", 44.0, 88.0, "csv")
    insert_brew(conn, 3, "lungo", "2026-06-02 11:00:00", 38.0, 90.0, "manual")
    conn.commit()

    stats = get_stats(conn)
    assert stats["total_brews"] == 4
    per_drink = {d["name"]: d["count"] for d in stats["per_drink"]}
    assert per_drink["espresso"] == 2
    assert per_drink["latte"] == 1
    assert per_drink["cappuccino"] == 0
    per_day = {d["day"]: d["count"] for d in stats["per_day"]}
    assert per_day == {"2026-06-01": 2, "2026-06-02": 2}


def _seed_range(conn):
    insert_brew(conn, 1, "espresso", "2026-06-01 08:00:00", 27.5, 92.0, "csv")
    insert_brew(conn, 1, "espresso", "2026-06-01 23:59:59", 26.0, 91.5, "csv")
    insert_brew(conn, 2, "latte", "2026-06-02 00:00:00", 44.0, 88.0, "csv")
    insert_brew(conn, 3, "lungo", "2026-06-03 11:00:00", 38.0, 90.0, "manual")
    conn.commit()


def test_stats_range_bounds(conn):
    _seed_range(conn)
    assert get_stats(conn)["total_brews"] == 4
    assert get_stats(conn, start="2026-06-02")["total_brews"] == 2
    assert get_stats(conn, end="2026-06-01")["total_brews"] == 2
    assert get_stats(conn, start="2026-06-02", end="2026-06-02")["total_brews"] == 1
    # end day is inclusive up to 23:59:59; next day's 00:00:00 is out
    stats = get_stats(conn, start="2026-06-01", end="2026-06-01")
    assert stats["total_brews"] == 2
    assert stats["per_day"] == [{"day": "2026-06-01", "count": 2}]


def test_stats_range_per_drink_and_per_day(conn):
    _seed_range(conn)
    stats = get_stats(conn, start="2026-06-02", end="2026-06-03")
    per_drink = {d["name"]: d["count"] for d in stats["per_drink"]}
    assert per_drink["espresso"] == 0
    assert per_drink["latte"] == 1
    assert per_drink["lungo"] == 1
    assert {d["day"]: d["count"] for d in stats["per_day"]} == {
        "2026-06-02": 1,
        "2026-06-03": 1,
    }


def test_stats_empty_range_keeps_all_drinks(conn):
    _seed_range(conn)
    stats = get_stats(conn, start="2026-07-01", end="2026-07-31")
    assert stats["total_brews"] == 0
    assert stats["per_day"] == []
    assert len(stats["per_drink"]) == len(DRINK_TYPES)
    assert all(d["count"] == 0 for d in stats["per_drink"])


def test_machine_health_range(conn):
    _seed_range(conn)
    insert_maintenance(conn, 1, "descale", "2026-06-04 08:00:00")
    conn.commit()
    health = get_machine_health(conn, 1, start="2026-06-02", end="2026-06-30")
    assert health["brew_count"] == 0
    assert health["specialty"] is None
    assert health["specialty_count"] == 0
    # current-state fields ignore the range
    assert health["last_brew"] == "2026-06-01 23:59:59"
    assert health["last_maintenance"]["type"] == "descale"

    health = get_machine_health(conn, 1, start="2026-06-01", end="2026-06-01")
    assert health["brew_count"] == 2
    assert health["specialty"] == "Espresso"
    assert health["specialty_count"] == 2


def test_machine_health(conn):
    insert_brew(conn, 4, "espresso", "2026-06-01 08:00:00", 27.0, 92.0, "csv")
    insert_maintenance(conn, 4, "descale", "2026-06-03 18:00:00", note="quarterly descale")
    insert_maintenance(conn, 4, "error", "2026-06-04 09:15:00", error_code="E42")
    conn.commit()

    health = get_machine_health(conn, 4)
    assert health["brew_count"] == 1
    assert health["last_brew"] == "2026-06-01 08:00:00"
    assert health["last_maintenance"]["type"] == "descale"
    assert health["recent_errors"][0]["error_code"] == "E42"


def test_machine_health_specialty(conn):
    insert_brew(conn, 1, "latte", "2026-06-01 08:00:00", 44.0, 88.0, "csv")
    insert_brew(conn, 1, "espresso", "2026-06-01 09:00:00", 27.0, 92.0, "csv")
    insert_brew(conn, 1, "espresso", "2026-06-01 10:00:00", 27.0, 92.0, "csv")
    # machine 2: tie between latte and espresso -> alphabetical key wins
    insert_brew(conn, 2, "latte", "2026-06-01 08:00:00", 44.0, 88.0, "csv")
    insert_brew(conn, 2, "espresso", "2026-06-01 09:00:00", 27.0, 92.0, "csv")
    conn.commit()

    assert get_machine_health(conn, 1)["specialty"] == "Espresso"
    assert get_machine_health(conn, 2)["specialty"] == "Espresso"
    assert get_machine_health(conn, 3)["specialty"] is None
    assert get_machine_health(conn, 1)["specialty_count"] == 2


def test_brews_since_maintenance(conn):
    insert_brew(conn, 1, "espresso", "2026-06-01 08:00:00", 27.0, 92.0, "csv")
    insert_maintenance(conn, 1, "descale", "2026-06-02 08:00:00")
    insert_brew(conn, 1, "espresso", "2026-06-03 08:00:00", 27.0, 92.0, "csv")
    insert_brew(conn, 1, "latte", "2026-06-03T09:00", 44.0, 88.0, "manual")
    conn.commit()

    assert get_machine_health(conn, 1)["brews_since_maintenance"] == 2
    assert get_machine_health(conn, 2)["brews_since_maintenance"] is None


def test_machine_health_unknown_machine(conn):
    assert get_machine_health(conn, 999) is None


def test_reset_db_clears_events(conn):
    insert_brew(conn, 1, "espresso", "2026-06-01 08:00:00", 27.0, 92.0, "csv")
    conn.commit()
    reset_db(conn)
    assert get_stats(conn)["total_brews"] == 0
    assert len(get_machines(conn)) == 4
