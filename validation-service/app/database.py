"""Configuration de la base de données SQLAlchemy pour le service de validation."""

import os
from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, declarative_base, sessionmaker

# Chemin absolu par défaut vers la base partagée créée par booking-api.
_DEFAULT_DB_PATH = Path(__file__).resolve().parents[2] / "booking-api" / "booking.db"
_DEFAULT_DATABASE_URL = f"sqlite:///{_DEFAULT_DB_PATH.as_posix()}"

DATABASE_URL = os.getenv("DATABASE_URL", _DEFAULT_DATABASE_URL)

# SQLite nécessite check_same_thread=False avec FastAPI, contrairement à PostgreSQL.
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

# pool_pre_ping : vérifie une connexion avant de la réutiliser. Après un redémarrage
# du pod postgres (Kubernetes), les anciennes connexions sont remplacées au lieu
# de faire échouer la première requête.
engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db() -> Generator[Session, None, None]:
    """Fournit une session de base de données par requête puis la ferme."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
