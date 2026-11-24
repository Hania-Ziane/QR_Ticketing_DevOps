"""Modèles SQLAlchemy partagés (bookings, tickets) et table validations."""

from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from app.database import Base


def _utc_now() -> datetime:
    """Retourne l'horodatage UTC courant."""
    return datetime.now(timezone.utc)


class Booking(Base):
    """Réplique exacte du modèle Booking défini dans booking-api."""

    __tablename__ = "bookings"

    id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    passenger_name = Column(String(100), nullable=False)
    departure = Column(String(100), nullable=False)
    destination = Column(String(100), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utc_now)

    ticket = relationship("Ticket", back_populates="booking", uselist=False)


class Ticket(Base):
    """Réplique exacte du modèle Ticket défini dans booking-api."""

    __tablename__ = "tickets"

    id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    booking_id = Column(Integer, ForeignKey("bookings.id"), nullable=False, unique=True)
    qr_token = Column(String(64), nullable=False, unique=True, index=True)
    status = Column(String(20), nullable=False, default="VALID")
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utc_now)
    validated_at = Column(DateTime(timezone=True), nullable=True)

    booking = relationship("Booking", back_populates="ticket")


class Validation(Base):
    """Journalise chaque tentative de validation d'un billet par QR code."""

    __tablename__ = "validations"

    id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    ticket_id = Column(Integer, ForeignKey("tickets.id"), nullable=True)
    validated_at = Column(DateTime(timezone=True), nullable=False, default=_utc_now)
    result = Column(String(20), nullable=False)
