"""Modèles SQLAlchemy pour les réservations et les billets."""

from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from app.database import Base


def _utc_now() -> datetime:
    """Retourne l'horodatage UTC courant."""
    return datetime.now(timezone.utc)


class Booking(Base):
    """Représente une réservation de trajet effectuée par un passager."""

    __tablename__ = "bookings"

    id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    passenger_name = Column(String(100), nullable=False)
    departure = Column(String(100), nullable=False)
    destination = Column(String(100), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utc_now)

    # Relation 1-1 entre une réservation et son billet généré.
    ticket = relationship("Ticket", back_populates="booking", uselist=False)


class Ticket(Base):
    """Représente un billet associé à une réservation et identifié par un jeton QR."""

    __tablename__ = "tickets"

    id = Column(Integer, primary_key=True, autoincrement=True, index=True)
    booking_id = Column(Integer, ForeignKey("bookings.id"), nullable=False, unique=True)
    qr_token = Column(String(64), nullable=False, unique=True, index=True)
    # Hypothèse Student 2 : statut en majuscules "VALID" ou "USED", défaut "VALID".
    status = Column(String(20), nullable=False, default="VALID")
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utc_now)
    validated_at = Column(DateTime(timezone=True), nullable=True)

    booking = relationship("Booking", back_populates="ticket")
