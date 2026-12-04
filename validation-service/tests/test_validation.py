"""Tests unitaires et de contrat pour le service Validation Service."""

import importlib.util
import sys
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from prometheus_client import REGISTRY
from sqlalchemy import DateTime, Integer, String, create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

# Assure l'import du package app/ même lorsque pytest est lancé directement.
SERVICE_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SERVICE_ROOT))

from app.database import Base, get_db
from app.main import app
from app.models import Booking, Ticket, Validation

# Base SQLite en mémoire isolée : n'utilise jamais booking-api/booking.db.
SQLALCHEMY_TEST_URL = "sqlite:///:memory:"
test_engine = create_engine(
    SQLALCHEMY_TEST_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


def override_get_db() -> Generator[Session, None, None]:
    """Fournit une session SQLite en mémoire isolée pour chaque test."""
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    """Crée toutes les tables en mémoire et fournit une session de test."""
    Base.metadata.create_all(bind=test_engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    """Fournit un TestClient avec get_db redirigé vers la base en mémoire."""
    app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


@pytest.fixture()
def valid_ticket(db_session: Session) -> Ticket:
    """Insère une réservation et un billet VALID avec un jeton QR connu."""
    booking = Booking(
        passenger_name="Ahmed",
        departure="Algiers",
        destination="Oran",
    )
    db_session.add(booking)
    db_session.flush()

    ticket = Ticket(
        booking_id=booking.id,
        qr_token="valid-token-123",
        status="VALID",
    )
    db_session.add(ticket)
    db_session.commit()
    db_session.refresh(ticket)
    return ticket


def test_health_check(client: TestClient) -> None:
    """GET /health doit renvoyer 200 et {"status": "ok"}."""
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_validate_valid_ticket_returns_200(
    client: TestClient, valid_ticket: Ticket
) -> None:
    """POST /validate/ sur un billet VALID renvoie 200 {"result": "VALID"}."""
    response = client.post("/validate/", json={"qr_token": valid_ticket.qr_token})
    assert response.status_code == 200
    assert response.json() == {"result": "VALID"}


def test_validate_marks_ticket_used_and_sets_validated_at(
    client: TestClient, db_session: Session, valid_ticket: Ticket
) -> None:
    """Après validation réussie, le billet passe à USED avec validated_at renseigné."""
    response = client.post("/validate/", json={"qr_token": valid_ticket.qr_token})
    assert response.status_code == 200

    db_session.expire_all()
    updated = db_session.query(Ticket).filter(Ticket.id == valid_ticket.id).first()
    assert updated is not None
    assert updated.status == "USED"
    assert updated.validated_at is not None


def test_validate_already_used_ticket_returns_409(
    client: TestClient, valid_ticket: Ticket
) -> None:
    """Une seconde validation du même jeton renvoie 409 {"result": "ALREADY USED"}."""
    first = client.post("/validate/", json={"qr_token": valid_ticket.qr_token})
    assert first.status_code == 200

    second = client.post("/validate/", json={"qr_token": valid_ticket.qr_token})
    assert second.status_code == 409
    assert second.json() == {"result": "ALREADY USED"}


def test_validate_unknown_token_returns_404(client: TestClient) -> None:
    """Un jeton inconnu renvoie 404 {"result": "NOT FOUND"}."""
    response = client.post("/validate/", json={"qr_token": "unknown-token-xyz"})
    assert response.status_code == 404
    assert response.json() == {"result": "NOT FOUND"}


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"qr_token": ""},
        {"qr_token": "x" * 65},
        {"qr_token": "valid-token-123", "extra": "unexpected"},
    ],
)
def test_validate_invalid_payload_returns_422_and_records_nothing(
    client: TestClient, db_session: Session, payload: dict
) -> None:
    """Champ manquant, vide, trop long ou inconnu -> 422 et aucune trace enregistrée."""
    response = client.post("/validate/", json=payload)
    assert response.status_code == 422
    assert db_session.query(Validation).count() == 0


def test_validation_rows_created_for_success_and_already_used(
    client: TestClient, db_session: Session, valid_ticket: Ticket
) -> None:
    """Vérifie la journalisation SUCCESS puis REJECTED avec ticket_id conservé."""
    client.post("/validate/", json={"qr_token": valid_ticket.qr_token})
    client.post("/validate/", json={"qr_token": valid_ticket.qr_token})

    rows = db_session.query(Validation).order_by(Validation.id.asc()).all()
    assert len(rows) == 2
    assert rows[0].result == "SUCCESS"
    assert rows[0].ticket_id == valid_ticket.id
    assert rows[0].validated_at is not None

    assert rows[1].result == "REJECTED"
    assert rows[1].ticket_id == valid_ticket.id
    assert rows[1].validated_at is not None


def test_unknown_token_creates_rejected_row_with_null_ticket_id(
    client: TestClient, db_session: Session
) -> None:
    """Un jeton inconnu enregistre une ligne REJECTED avec ticket_id nul."""
    response = client.post("/validate/", json={"qr_token": "does-not-exist"})
    assert response.status_code == 404

    rows = db_session.query(Validation).all()
    assert len(rows) == 1
    assert rows[0].result == "REJECTED"
    assert rows[0].ticket_id is None


def test_shared_models_match_booking_api_schema() -> None:
    """Vérifie que bookings et tickets correspondent exactement au schéma de booking-api."""
    expected_bookings = {
        "id": (Integer, False, True),
        "passenger_name": (String, False, False),
        "departure": (String, False, False),
        "destination": (String, False, False),
        "created_at": (DateTime, False, False),
    }
    expected_tickets = {
        "id": (Integer, False, True),
        "booking_id": (Integer, False, False),
        "qr_token": (String, False, False),
        "status": (String, False, False),
        "created_at": (DateTime, False, False),
        "validated_at": (DateTime, True, False),
    }

    assert set(Booking.__table__.columns.keys()) == set(expected_bookings.keys())
    for col_name, (col_type, nullable, primary_key) in expected_bookings.items():
        col = Booking.__table__.columns[col_name]
        assert isinstance(col.type, col_type)
        assert col.nullable is nullable
        assert col.primary_key is primary_key

    assert set(Ticket.__table__.columns.keys()) == set(expected_tickets.keys())
    for col_name, (col_type, nullable, primary_key) in expected_tickets.items():
        col = Ticket.__table__.columns[col_name]
        assert isinstance(col.type, col_type)
        assert col.nullable is nullable
        assert col.primary_key is primary_key

    assert Booking.__table__.columns["passenger_name"].type.length == 100
    assert Booking.__table__.columns["departure"].type.length == 100
    assert Booking.__table__.columns["destination"].type.length == 100
    assert Ticket.__table__.columns["qr_token"].type.length == 64
    assert Ticket.__table__.columns["status"].type.length == 20

    # Si booking-api/ est présent dans le dépôt, compare directement ses métadonnées.
    booking_models_path = SERVICE_ROOT.parent / "booking-api" / "app" / "models.py"
    if booking_models_path.exists():
        booking_api_root = str(SERVICE_ROOT.parent / "booking-api")
        saved_app_modules = {
            k: sys.modules.pop(k)
            for k in list(sys.modules)
            if k == "app" or k.startswith("app.")
        }
        sys.path.insert(0, booking_api_root)
        try:
            spec = importlib.util.spec_from_file_location(
                "booking_api_models", booking_models_path
            )
            assert spec is not None and spec.loader is not None
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)

            for table_cls, local_cls in (
                (module.Booking, Booking),
                (module.Ticket, Ticket),
            ):
                assert list(table_cls.__table__.columns.keys()) == list(
                    local_cls.__table__.columns.keys()
                )
                for name in local_cls.__table__.columns.keys():
                    c_booking = table_cls.__table__.columns[name]
                    c_local = local_cls.__table__.columns[name]
                    assert type(c_booking.type) is type(c_local.type)
                    assert c_booking.nullable == c_local.nullable
                    assert c_booking.primary_key == c_local.primary_key
        finally:
            if sys.path and sys.path[0] == booking_api_root:
                sys.path.pop(0)
            for k in list(sys.modules):
                if k == "app" or k.startswith("app."):
                    sys.modules.pop(k, None)
            sys.modules.update(saved_app_modules)


def _validations(result: str) -> float:
    """Lit la valeur actuelle du compteur Prometheus pour un résultat donné."""
    return REGISTRY.get_sample_value("ticket_validations_total", {"result": result}) or 0.0


def test_metrics_endpoint_exposes_validation_counter(client: TestClient) -> None:
    """GET /metrics renvoie le format Prometheus avec le compteur de validations."""
    response = client.get("/metrics")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    assert 'ticket_validations_total{result="valid"}' in response.text


def test_metrics_count_each_validation_result(
    client: TestClient, valid_ticket: Ticket
) -> None:
    """Chaque résultat (valid, already_used, not_found) incrémente son compteur."""
    before = {r: _validations(r) for r in ("valid", "already_used", "not_found")}
    client.post("/validate/", json={"qr_token": valid_ticket.qr_token})
    client.post("/validate/", json={"qr_token": valid_ticket.qr_token})
    client.post("/validate/", json={"qr_token": "unknown-token"})
    assert _validations("valid") == before["valid"] + 1
    assert _validations("already_used") == before["already_used"] + 1
    assert _validations("not_found") == before["not_found"] + 1
