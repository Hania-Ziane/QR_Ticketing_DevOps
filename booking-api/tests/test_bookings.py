"""Tests unitaires et d'intégration pour le service Booking API."""

import sys
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from prometheus_client import REGISTRY
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

# Assure l'import du package app/ même lorsque pytest est lancé directement.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import Base, get_db
from app.main import app

# Base SQLite en mémoire partagée entre les connexions pendant un test.
SQLALCHEMY_TEST_URL = "sqlite:///:memory:"
test_engine = create_engine(
    SQLALCHEMY_TEST_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


def override_get_db() -> Generator[Session, None, None]:
    """Fournit une session SQLite en mémoire pour isoler les tests."""
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture()
def client() -> Generator[TestClient, None, None]:
    """Prépare une base propre et un client de test FastAPI pour chaque test."""
    Base.metadata.create_all(bind=test_engine)
    app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=test_engine)


def test_health_check(client: TestClient) -> None:
    """GET /health doit renvoyer 200 avec status ok."""
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_create_booking_success(client: TestClient) -> None:
    """POST /bookings/ valide crée la réservation et un billet au statut VALID."""
    payload = {
        "passenger_name": "Ahmed",
        "departure": "Algiers",
        "destination": "Oran",
    }
    response = client.post("/bookings/", json=payload)
    assert response.status_code == 201
    data = response.json()
    assert data["booking_id"] == 1
    assert data["ticket_id"] == 1
    assert data["passenger_name"] == "Ahmed"
    assert data["departure"] == "Algiers"
    assert data["destination"] == "Oran"
    assert data["status"] == "VALID"


@pytest.mark.parametrize(
    "payload",
    [
        {"passenger_name": "", "departure": "Algiers", "destination": "Oran"},
        {"passenger_name": "   ", "departure": "Algiers", "destination": "Oran"},
        {
            "passenger_name": "Ahmed",
            "departure": "Algiers",
            "destination": "Oran",
            "seats": 2,
        },
        {"passenger_name": "Ahmed", "departure": "Algiers"},
    ],
)
def test_create_booking_invalid_payload_returns_422(
    client: TestClient, payload: dict
) -> None:
    """POST /bookings/ avec nom vide, champ manquant ou seats doit renvoyer 422."""
    response = client.post("/bookings/", json=payload)
    assert response.status_code == 422


def test_get_booking_found_and_not_found(client: TestClient) -> None:
    """GET /bookings/{id} renvoie la réservation existante ou 404 si absente."""
    created = client.post(
        "/bookings/",
        json={"passenger_name": "Sara", "departure": "Oran", "destination": "Constantine"},
    ).json()

    ok_resp = client.get(f"/bookings/{created['booking_id']}")
    assert ok_resp.status_code == 200
    assert ok_resp.json()["ticket_id"] == created["ticket_id"]

    not_found_resp = client.get("/bookings/999")
    assert not_found_resp.status_code == 404


def test_get_ticket_returns_valid_ticket(client: TestClient) -> None:
    """GET /tickets/{id} renvoie le billet créé avec le statut VALID et un jeton opaque."""
    created = client.post(
        "/bookings/",
        json={"passenger_name": "Ahmed", "departure": "Algiers", "destination": "Oran"},
    ).json()
    ticket_id = created["ticket_id"]

    response = client.get(f"/tickets/{ticket_id}")
    assert response.status_code == 200
    data = response.json()
    assert data["ticket_id"] == ticket_id
    assert data["booking_id"] == created["booking_id"]
    assert data["status"] == "VALID"
    assert data["validated_at"] is None
    assert len(data["qr_token"]) >= 16
    assert "Ahmed" not in data["qr_token"]
    assert "Algiers" not in data["qr_token"]
    assert "Oran" not in data["qr_token"]


def test_get_ticket_not_found(client: TestClient) -> None:
    """GET /tickets/{id} avec un id inexistant doit renvoyer 404."""
    response = client.get("/tickets/9999")
    assert response.status_code == 404


def test_get_ticket_qr_returns_png(client: TestClient) -> None:
    """GET /tickets/{id}/qr renvoie 200, image/png et la signature binaire PNG."""
    created = client.post(
        "/bookings/",
        json={"passenger_name": "Ahmed", "departure": "Algiers", "destination": "Oran"},
    ).json()
    ticket_id = created["ticket_id"]

    response = client.get(f"/tickets/{ticket_id}/qr")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.content.startswith(b"\x89PNG")


def test_get_ticket_qr_not_found(client: TestClient) -> None:
    """GET /tickets/{id}/qr avec un id inexistant doit renvoyer 404."""
    response = client.get("/tickets/9999/qr")
    assert response.status_code == 404


def test_metrics_endpoint_counts_bookings(client: TestClient) -> None:
    """GET /metrics expose bookings_created_total, incrémenté à chaque réservation."""
    before = REGISTRY.get_sample_value("bookings_created_total") or 0.0
    client.post(
        "/bookings/",
        json={"passenger_name": "Ahmed", "departure": "Algiers", "destination": "Oran"},
    )
    response = client.get("/metrics")
    assert response.status_code == 200
    assert "bookings_created_total" in response.text
    assert REGISTRY.get_sample_value("bookings_created_total") == before + 1
