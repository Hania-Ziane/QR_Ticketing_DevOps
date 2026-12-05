"""Configuration de la base de données SQLAlchemy pour Booking API."""

import os
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, declarative_base, sessionmaker

# URL de connexion lue depuis l'environnement, avec SQLite local par défaut pour le développement.
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./booking.db")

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
