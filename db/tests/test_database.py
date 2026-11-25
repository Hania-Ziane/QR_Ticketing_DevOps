"""Database tests (Student 2). They need a real, empty PostgreSQL.

Run them with ./scripts/test-db.sh, which starts a throwaway postgres
container, runs these tests in a python container and removes everything.
"""

import os
import threading
from pathlib import Path

import psycopg2
import pytest
from psycopg2 import errors

DB_DIR = Path(__file__).resolve().parents[1]
SCHEMA_SQL = (DB_DIR / "init" / "01-schema.sql").read_text()
# same file we use with psql, only the psql variable is changed for psycopg2
VALIDATE_SQL = (DB_DIR / "queries" / "validate_ticket.sql").read_text().replace(
    ":'token'", "%(token)s"
)
MONITORING_SQL = (DB_DIR / "queries" / "monitoring.sql").read_text()

DATABASE_URL = os.environ["DATABASE_URL"]


def connect():
    conn = psycopg2.connect(DATABASE_URL)
    conn.autocommit = True
    return conn


@pytest.fixture(scope="session", autouse=True)
def schema():
    with connect() as conn, conn.cursor() as cur:
        cur.execute(SCHEMA_SQL)


@pytest.fixture()
def cur():
    conn = connect()
    c = conn.cursor()
    # start every test from empty tables
    c.execute("TRUNCATE validations, tickets, bookings RESTART IDENTITY CASCADE")
    yield c
    c.close()
    conn.close()


def make_ticket(cur, token):
    cur.execute(
        "INSERT INTO bookings (passenger_name, departure, destination) "
        "VALUES ('Test', 'Boumerdes', 'Algiers') RETURNING id"
    )
    booking_id = cur.fetchone()[0]
    cur.execute(
        "INSERT INTO tickets (booking_id, qr_token) VALUES (%s, %s) RETURNING id",
        (booking_id, token),
    )
    return cur.fetchone()[0]


def validate(cur, token):
    cur.execute(VALIDATE_SQL, {"token": token})
    ticket_id, result, _ = cur.fetchone()
    return ticket_id, result


def test_tables_and_columns_exist(cur):
    expected = {
        "bookings": {"id", "passenger_name", "departure", "destination", "created_at"},
        "tickets": {"id", "booking_id", "qr_token", "status", "created_at", "validated_at"},
        "validations": {"id", "ticket_id", "validated_at", "result"},
    }
    for table, columns in expected.items():
        cur.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_name = %s",
            (table,),
        )
        assert {row[0] for row in cur.fetchall()} == columns


def test_qr_token_is_unique(cur):
    make_ticket(cur, "same-token")
    with pytest.raises(errors.UniqueViolation):
        make_ticket(cur, "same-token")


def test_status_must_be_valid_or_used(cur):
    ticket_id = make_ticket(cur, "tok-status")
    with pytest.raises(errors.CheckViolation):
        cur.execute("UPDATE tickets SET status = 'BROKEN' WHERE id = %s", (ticket_id,))


def test_second_validation_is_refused(cur):
    ticket_id = make_ticket(cur, "tok-1")

    assert validate(cur, "tok-1") == (ticket_id, "SUCCESS")
    assert validate(cur, "tok-1") == (ticket_id, "REJECTED")

    cur.execute("SELECT status, validated_at FROM tickets WHERE id = %s", (ticket_id,))
    status, validated_at = cur.fetchone()
    assert status == "USED"
    assert validated_at is not None

    cur.execute("SELECT result FROM validations ORDER BY id")
    assert [r[0] for r in cur.fetchall()] == ["SUCCESS", "REJECTED"]


def test_unknown_token_is_logged_as_rejected(cur):
    assert validate(cur, "does-not-exist") == (None, "REJECTED")
    cur.execute("SELECT count(*) FROM validations WHERE ticket_id IS NULL")
    assert cur.fetchone()[0] == 1


def test_simultaneous_validations_only_one_wins(cur):
    """10 scanners send the same token at the same moment, each with its own
    connection (like several replicas of validation-service)."""
    make_ticket(cur, "tok-race")
    scanners = 10
    barrier = threading.Barrier(scanners)
    results = []

    def scan():
        conn = connect()
        try:
            c = conn.cursor()
            barrier.wait()
            results.append(validate(c, "tok-race")[1])
        finally:
            conn.close()

    threads = [threading.Thread(target=scan) for _ in range(scanners)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert results.count("SUCCESS") == 1
    assert results.count("REJECTED") == scanners - 1


def test_log_cannot_have_two_success_rows_for_one_ticket(cur):
    ticket_id = make_ticket(cur, "tok-log")
    cur.execute(
        "INSERT INTO validations (ticket_id, result) VALUES (%s, 'SUCCESS')", (ticket_id,)
    )
    with pytest.raises(errors.UniqueViolation):
        cur.execute(
            "INSERT INTO validations (ticket_id, result) VALUES (%s, 'SUCCESS')",
            (ticket_id,),
        )


def test_monitoring_query_counts_validations(cur):
    make_ticket(cur, "tok-m")
    validate(cur, "tok-m")
    validate(cur, "tok-m")
    validate(cur, "unknown")
    first_query = MONITORING_SQL.split(";")[0]
    cur.execute(first_query)
    assert cur.fetchone() == (3, 1, 2)
