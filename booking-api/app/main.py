"""Point d'entrée FastAPI et routes du service Booking API."""

import secrets
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Response, status
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest
from sqlalchemy.orm import Session

from app.database import Base, engine, get_db
from app.models import Booking, Ticket
from app.qr_generator import make_qr_png
from app.schemas import BookingCreate, BookingResponse, HealthResponse, TicketResponse


# Métrique Prometheus (monitoring, Student 5) : nombre de réservations créées.
BOOKINGS = Counter("bookings_created_total", "Nombre de réservations créées.")


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Initialise les tables au démarrage de l'application."""
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="Booking API - Smart Transit and QR Ticketing System",
    version="1.1.0",
    lifespan=lifespan,
)


def _to_booking_response(booking: Booking, ticket: Ticket) -> BookingResponse:
    """Construit la réponse normalisée d'une réservation et de son billet."""
    return BookingResponse(
        booking_id=booking.id,
        ticket_id=ticket.id,
        passenger_name=booking.passenger_name,
        departure=booking.departure,
        destination=booking.destination,
        status=ticket.status,
    )


@app.get("/health", response_model=HealthResponse, status_code=status.HTTP_200_OK)
def health_check() -> HealthResponse:
    """Vérifie que le service Booking API est opérationnel."""
    return HealthResponse(status="ok")


@app.get("/metrics", include_in_schema=False)
def metrics() -> Response:
    """Expose les métriques au format Prometheus."""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/bookings/", response_model=BookingResponse, status_code=status.HTTP_201_CREATED)
def create_booking(payload: BookingCreate, db: Session = Depends(get_db)) -> BookingResponse:
    """Crée une réservation et émet un billet associé au statut VALID."""
    booking = Booking(
        passenger_name=payload.passenger_name,
        departure=payload.departure,
        destination=payload.destination,
    )
    db.add(booking)
    db.flush()

    # Jeton opaque aléatoire : aucune donnée personnelle ni trajet n'y figure.
    ticket = Ticket(
        booking_id=booking.id,
        qr_token=secrets.token_urlsafe(16),
        status="VALID",
    )
    db.add(ticket)
    db.commit()
    db.refresh(booking)
    db.refresh(ticket)
    BOOKINGS.inc()

    return _to_booking_response(booking, ticket)


@app.get("/bookings/{booking_id}", response_model=BookingResponse, status_code=status.HTTP_200_OK)
def get_booking(booking_id: int, db: Session = Depends(get_db)) -> BookingResponse:
    """Récupère une réservation existante et son ticket_id associé."""
    booking = db.query(Booking).filter(Booking.id == booking_id).first()
    if booking is None or booking.ticket is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Réservation introuvable.",
        )
    return _to_booking_response(booking, booking.ticket)


@app.get("/tickets/{ticket_id}", response_model=TicketResponse, status_code=status.HTTP_200_OK)
def get_ticket(ticket_id: int, db: Session = Depends(get_db)) -> TicketResponse:
    """Récupère les informations d'un billet sans modifier son statut."""
    ticket = db.query(Ticket).filter(Ticket.id == ticket_id).first()
    if ticket is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Billet introuvable.",
        )
    return TicketResponse(
        ticket_id=ticket.id,
        booking_id=ticket.booking_id,
        qr_token=ticket.qr_token,
        status=ticket.status,
        validated_at=ticket.validated_at,
    )


@app.get(
    "/tickets/{ticket_id}/qr",
    status_code=status.HTTP_200_OK,
    responses={200: {"content": {"image/png": {}}}},
)
def get_ticket_qr(ticket_id: int, db: Session = Depends(get_db)) -> Response:
    """Génère et renvoie l'image PNG du QR code correspondant au billet."""
    ticket = db.query(Ticket).filter(Ticket.id == ticket_id).first()
    if ticket is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Billet introuvable.",
        )
    png_bytes = make_qr_png(ticket.qr_token)
    return Response(content=png_bytes, media_type="image/png")
