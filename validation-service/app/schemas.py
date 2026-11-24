"""Schémas Pydantic de requête et de réponse pour Validation Service."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class HealthResponse(BaseModel):
    """Réponse du point de santé de l'API."""

    status: str


class ValidateRequest(BaseModel):
    """Corps de requête attendu pour valider un billet via son jeton QR."""

    model_config = ConfigDict(extra="forbid")

    qr_token: str = Field(..., min_length=1, max_length=64)


class ValidTicketResponse(BaseModel):
    """Réponse renvoyée lorsqu'un billet valide vient d'être consommé (200)."""

    result: Literal["VALID"] = "VALID"


class AlreadyUsedResponse(BaseModel):
    """Réponse renvoyée lorsqu'un billet a déjà été utilisé (409)."""

    result: Literal["ALREADY USED"] = "ALREADY USED"


class NotFoundResponse(BaseModel):
    """Réponse renvoyée lorsque le jeton QR ne correspond à aucun billet (404)."""

    result: Literal["NOT FOUND"] = "NOT FOUND"
