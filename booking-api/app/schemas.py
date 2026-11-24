"""Schémas Pydantic de requête et de réponse pour Booking API."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class HealthResponse(BaseModel):
    """Réponse du point de santé de l'API."""

    status: str


class BookingCreate(BaseModel):
    """Données attendues lors de la création d'une réservation."""

    # Refuse les champs non prévus (ex. seats) avec une erreur 422.
    model_config = ConfigDict(extra="forbid")

    passenger_name: str = Field(..., min_length=1, max_length=100)
    departure: str = Field(..., min_length=1, max_length=100)
    destination: str = Field(..., min_length=1, max_length=100)

    @field_validator("passenger_name", "departure", "destination")
    @classmethod
    def must_not_be_blank(cls, value: str) -> str:
        """Vérifie que les champs texte ne contiennent pas uniquement des espaces."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Ce champ ne peut pas être vide.")
        return cleaned


class BookingResponse(BaseModel):
    """Représentation d'une réservation et de son billet associé."""

    booking_id: int
    ticket_id: int
    passenger_name: str
    departure: str
    destination: str
    status: Literal["VALID", "USED"]


class TicketResponse(BaseModel):
    """Représentation détaillée d'un billet (sans modification de statut)."""

    # Hypothèse Student 2 : le Validation Service lit qr_token, status et validated_at.
    ticket_id: int
    booking_id: int
    qr_token: str
    status: Literal["VALID", "USED"]
    validated_at: datetime | None = None
