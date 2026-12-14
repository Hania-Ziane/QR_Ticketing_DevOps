# Booking API — Smart Transit and QR Ticketing System

Le **Booking API** est le microservice responsable de la création des réservations de trajet et de l'émission des billets associés. Lors d'une réservation, il génère un jeton opaque aléatoire (`qr_token`) via `secrets.token_urlsafe(16)` (sans aucune donnée personnelle ni information de trajet), enregistre la réservation et le billet au statut initial `VALID`, et permet de consulter les billets ou de générer leur QR code au format PNG. Il partage la base de données avec le `validation-service`, qui met à jour le statut des billets lors du contrôle à l'embarquement.

## Structure du dossier

```text
booking-api/
├── app/
│   ├── __init__.py
│   ├── database.py
│   ├── main.py
│   ├── models.py
│   ├── qr_generator.py
│   └── schemas.py
├── tests/
│   └── test_bookings.py
├── .gitignore
├── README.md
└── requirements.txt
```

## Dépendances et installation

Dépendances principales (`requirements.txt`) : `fastapi[standard]`, `uvicorn[standard]`, `sqlalchemy`, `pydantic`, `psycopg2-binary`, `qrcode[pil]` et `pytest`.

```bash
cd booking-api
python -m venv venv
# Sous Linux / macOS : source venv/bin/activate
# Sous Windows (PowerShell) : .\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Configuration de la base de données (`DATABASE_URL`)

Le service lit la variable d'environnement `DATABASE_URL`. Si elle n'est pas définie, sa valeur par défaut est `"sqlite:///./booking.db"`, ce qui correspond à un **chemin relatif** au répertoire courant d'exécution (avec `check_same_thread=False` activé uniquement pour SQLite).

Pour que `booking-api` et `validation-service` utilisent **exactement le même fichier** `booking-api/booking.db`, il est indispensable de lancer `uvicorn` depuis l'intérieur du dossier `booking-api/`. Au démarrage, l'API crée automatiquement les tables `bookings` et `tickets` via `Base.metadata.create_all(bind=engine)`.

## Lancement en local

```bash
cd booking-api
uvicorn app.main:app --port 8000
```

## Tests unitaires et documentation Swagger

- Exécuter la suite de 11 tests isolés (base SQLite en mémoire, sans toucher à `booking.db`) :

```bash
cd booking-api
pytest
# Sous Windows si pytest.exe est bloqué ou hors venv activé : .\venv\Scripts\python.exe -m pytest
```

- Tester manuellement l'API dans Swagger UI : **`http://localhost:8000/docs`**.

## Contrat HTTP

| Méthode & Route | Corps / Entrée | Code | Réponse | Effet en base |
| --- | --- | --- | --- | --- |
| `GET /health` | — | `200` | `{"status": "ok"}` | Aucun |
| `POST /bookings/` | `{"passenger_name": "...", "departure": "...", "destination": "..."}` | `201` | `BookingResponse` (`booking_id`, `ticket_id`, `passenger_name`, `departure`, `destination`, `status: "VALID"`) | Création d'une ligne dans `bookings` et d'une ligne dans `tickets` |
| `POST /bookings/` | Champ manquant, vide / espaces seuls, > 100 car. ou champ inconnu (ex. `seats`) | `422` | Erreur de validation FastAPI | Aucune écriture |
| `GET /bookings/{booking_id}` | `booking_id` (entier) | `200` | `BookingResponse` | Lecture |
| `GET /bookings/{booking_id}` | `booking_id` inexistant | `404` | `{"detail": "Réservation introuvable."}` | Aucun |
| `GET /tickets/{ticket_id}` | `ticket_id` (entier) | `200` | `TicketResponse` (`ticket_id`, `booking_id`, `qr_token`, `status`, `validated_at`) | Lecture (sans modification de statut) |
| `GET /tickets/{ticket_id}` | `ticket_id` inexistant | `404` | `{"detail": "Billet introuvable."}` | Aucun |
| `GET /tickets/{ticket_id}/qr` | `ticket_id` (entier) | `200` | Image binaire PNG (`image/png`) | Lecture |
| `GET /tickets/{ticket_id}/qr` | `ticket_id` inexistant | `404` | `{"detail": "Billet introuvable."}` | Aucun |

## Limites connues

- **Chemin SQLite relatif** : la valeur par défaut `sqlite:///./booking.db` dépend du répertoire courant ; lancer le service hors de `booking-api/` crée un fichier `booking.db` séparé.
- **Base locale SQLite** : le partage d'un fichier `.db` entre deux services ne fonctionne qu'en local sur une même machine ; le passage à **PostgreSQL** via `DATABASE_URL` (`psycopg2-binary` déjà inclus dans `requirements.txt`) est prévu pour le déploiement distribué.
- **Accès non authentifié** : `GET /tickets/{ticket_id}` expose `qr_token` sans authentification ni contrôle d'accès dans ce périmètre MVP.