"""Configuration de la base de données SQLAlchemy pour Booking API."""

import os
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, declarative_base, sessionmaker

# URL de connexion lue depuis l'environnement, avec SQLite local par défaut pour le développement.
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./booking.db")

# SQLite nécessite check_same_thread=False avec FastAPI, contrairement à PostgreSQL.
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db() -> Generator[Session, None, None]:
    """Fournit une session de base de données par requête puis la ferme."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
