"""Tests for the database rules (Student 2).

They run against a real PostgreSQL that already has db/init/01-schema.sql.
scripts/test-db.sh starts a temporary one and runs them, so nothing touches
the real data. The connection comes from the PG* environment variables.
"""
import threading
from pathlib import Path

import psycopg2
import pytest
from psycopg2 import errors

QUERY_FILE = Path(__file__).parents[1] / "queries" / "validate_ticket.sql"


def connect():
    conn = psycopg2.connect("")  # empty string: use PGHOST, PGUSER, PGDATABASE
    conn.autocommit = True
    return conn


def validate_query():
    """validate_ticket.sql uses the psql variable :'token', psycopg2 uses %(token)s."""
    lines = [l for l in QUERY_FILE.read_text().splitlines() if not l.strip().startswith("--")]
    return "\n".join(lines).replace(":'token'", "%(token)s")


@pytest.fixture
def cur():
    conn = connect()
    c = conn.cursor()
    c.execute("TRUNCATE validations, tickets, bookings RESTART IDENTITY CASCADE")
    yield c
    conn.close()


def make_ticket(cur, token):
    cur.execute("INSERT INTO bookings (passenger_name, departure, destination) "
                "VALUES ('Test', 'Boumerdes', 'Algiers') RETURNING id")
    booking_id = cur.fetchone()[0]
    cur.execute("INSERT INTO tickets (booking_id, qr_token) VALUES (%s, %s) RETURNING id",
                (booking_id, token))
    return cur.fetchone()[0]


def test_tables_exist(cur):
    cur.execute("SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = 'public' ORDER BY table_name")
    assert [r[0] for r in cur.fetchall()] == ["bookings", "tickets", "validations"]


def test_same_qr_token_twice_is_refused(cur):
    make_ticket(cur, "token-a")
    with pytest.raises(errors.UniqueViolation):
        make_ticket(cur, "token-a")


def test_unknown_status_is_refused(cur):
    ticket_id = make_ticket(cur, "token-b")
    with pytest.raises(errors.CheckViolation):
        cur.execute("UPDATE tickets SET status = 'LOST' WHERE id = %s", (ticket_id,))


def test_used_ticket_needs_a_date(cur):
    ticket_id = make_ticket(cur, "token-c")
    with pytest.raises(errors.CheckViolation):
        cur.execute("UPDATE tickets SET status = 'USED' WHERE id = %s", (ticket_id,))


def test_only_one_success_per_ticket(cur):
    ticket_id = make_ticket(cur, "token-d")
    cur.execute("INSERT INTO validations (ticket_id, result) VALUES (%s, 'SUCCESS')", (ticket_id,))
    cur.execute("INSERT INTO validations (ticket_id, result) VALUES (%s, 'REJECTED')", (ticket_id,))
    with pytest.raises(errors.UniqueViolation):
        cur.execute("INSERT INTO validations (ticket_id, result) VALUES (%s, 'SUCCESS')", (ticket_id,))


def test_delete_booking_removes_ticket_but_keeps_history(cur):
    ticket_id = make_ticket(cur, "token-e")
    cur.execute("INSERT INTO validations (ticket_id, result) VALUES (%s, 'SUCCESS')", (ticket_id,))
    cur.execute("DELETE FROM bookings")
    cur.execute("SELECT count(*) FROM tickets")
    assert cur.fetchone()[0] == 0
    cur.execute("SELECT ticket_id, result FROM validations")
    assert cur.fetchall() == [(None, "SUCCESS")]


def test_validate_query_accepts_once_then_refuses(cur):
    ticket_id = make_ticket(cur, "token-f")
    sql = validate_query()
    cur.execute(sql, {"token": "token-f"})
    assert cur.fetchone()[:2] == (ticket_id, "SUCCESS")
    cur.execute(sql, {"token": "token-f"})
    assert cur.fetchone()[:2] == (ticket_id, "REJECTED")
    cur.execute(sql, {"token": "does-not-exist"})
    assert cur.fetchone()[:2] == (None, "REJECTED")


def test_ten_scanners_at_the_same_time_only_one_wins(cur):
    make_ticket(cur, "token-race")
    sql = validate_query()
    start = threading.Barrier(10)
    results = []

    def scan():
        conn = connect()
        c = conn.cursor()
        start.wait()  # all 10 threads send the query at the same moment
        c.execute(sql, {"token": "token-race"})
        results.append(c.fetchone()[1])
        conn.close()

    threads = [threading.Thread(target=scan) for _ in range(10)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert sorted(results) == ["REJECTED"] * 9 + ["SUCCESS"]
    cur.execute("SELECT status FROM tickets WHERE qr_token = 'token-race'")
    assert cur.fetchone()[0] == "USED"
