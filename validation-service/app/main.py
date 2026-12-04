"""Point d'entrée FastAPI et routes du service Validation Service."""

from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, status
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.database import engine, get_db
from app.models import Ticket, Validation
from app.schemas import (
    AlreadyUsedResponse,
    HealthResponse,
    NotFoundResponse,
    ValidateRequest,
    ValidTicketResponse,
)


# Métrique Prometheus (monitoring, Student 5) : nombre de validations par résultat.
# Chaque pod compte ses propres validations, Prometheus fait la somme.
VALIDATIONS = Counter(
    "ticket_validations_total",
    "Nombre de validations de billets, par résultat.",
    ["result"],
)
for _result in ("valid", "already_used", "not_found"):
    VALIDATIONS.labels(result=_result)  # séries visibles à 0 dès le démarrage


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Crée uniquement la table validations au démarrage du service."""
    Validation.__table__.create(bind=engine, checkfirst=True)
    yield


app = FastAPI(
    title="Validation Service - Smart Transit and QR Ticketing System",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/health", response_model=HealthResponse, status_code=status.HTTP_200_OK)
def health_check() -> HealthResponse:
    """Vérifie que le service de validation est opérationnel."""
    return HealthResponse(status="ok")


@app.get("/metrics", include_in_schema=False)
def metrics() -> Response:
    """Expose les métriques au format Prometheus."""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post(
    "/validate/",
    response_model=ValidTicketResponse,
    status_code=status.HTTP_200_OK,
    responses={
        404: {"model": NotFoundResponse},
        409: {"model": AlreadyUsedResponse},
    },
)
def validate_ticket(
    payload: ValidateRequest, db: Session = Depends(get_db)
) -> ValidTicketResponse | JSONResponse:
    """Valide atomiquement un billet à partir de son qr_token et journalise l'opération."""
    now = datetime.now(timezone.utc)
    try:
        # Mise à jour conditionnelle atomique : empêche toute double validation concurrente.
        result = db.execute(
            update(Ticket)
            .where(Ticket.qr_token == payload.qr_token, Ticket.status == "VALID")
            .values(status="USED", validated_at=now)
        )

        if result.rowcount == 1:
            ticket = db.query(Ticket).filter(Ticket.qr_token == payload.qr_token).first()
            db.add(
                Validation(
                    ticket_id=ticket.id,
                    validated_at=now,
                    result="SUCCESS",
                )
            )
            db.commit()
            VALIDATIONS.labels(result="valid").inc()
            return ValidTicketResponse(result="VALID")

        # Aucune ligne mise à jour : distingue billet déjà utilisé (409) ou inexistant (404).
        existing_ticket = (
            db.query(Ticket).filter(Ticket.qr_token == payload.qr_token).first()
        )
        if existing_ticket is not None:
            db.add(
                Validation(
                    ticket_id=existing_ticket.id,
                    validated_at=now,
                    result="REJECTED",
                )
            )
            db.commit()
            VALIDATIONS.labels(result="already_used").inc()
            return JSONResponse(
                status_code=status.HTTP_409_CONFLICT,
                content=AlreadyUsedResponse().model_dump(),
            )

        db.add(
            Validation(
                ticket_id=None,
                validated_at=now,
                result="REJECTED",
            )
        )
        db.commit()
        VALIDATIONS.labels(result="not_found").inc()
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content=NotFoundResponse().model_dump(),
        )
    except Exception:
        db.rollback()
        raise
