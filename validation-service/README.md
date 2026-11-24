# Validation Service — Smart Transit and QR Ticketing System

Le **Validation Service** est le microservice chargé de contrôler la validité des billets de transport lors de l'embarquement à partir du jeton contenu dans le QR code (`qr_token`). Il vérifie si un billet existe et s'il est encore au statut `VALID`, le fait passer atomiquement au statut `USED` avec un horodatage UTC, et refuse toute réutilisation ou jeton inconnu. Chaque tentative de validation (acceptée ou rejetée) est enregistrée dans la table `validations`.

## Structure du dossier

```text
validation-service/
├── app/
│   ├── __init__.py
│   ├── database.py
│   ├── main.py
│   ├── models.py
│   └── schemas.py
├── tests/
│   └── test_validation.py
├── .gitignore
├── README.md
└── requirements.txt
```

## Dépendances et installation

Dépendances principales (`requirements.txt`) : `fastapi[standard]`, `uvicorn[standard]`, `sqlalchemy`, `pydantic` et `pytest`.

```bash
cd validation-service
python -m venv venv
# Sous Linux / macOS : source venv/bin/activate
# Sous Windows (PowerShell) : .\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Configuration de la base de données (`DATABASE_URL`)

Le service lit la variable d'environnement `DATABASE_URL`. Si elle n'est pas définie, sa valeur par défaut est calculée dynamiquement à partir de `Path(__file__)` pour pointer vers le chemin absolu de `../booking-api/booking.db` (par exemple `sqlite:////<chemin_absolu>/booking-api/booking.db` sous Linux, ou `sqlite:///C:/.../booking-api/booking.db` sous Windows).

Les deux services (`booking-api` et `validation-service`) doivent pointer vers **exactement le même fichier SQLite** afin que les billets créés par l'API de réservation soient immédiatement visibles lors du scan et que le passage au statut `USED` soit partagé entre les deux services, quel que soit le répertoire depuis lequel `uvicorn` est lancé.

## Lancement en local

```bash
cd validation-service
uvicorn app.main:app --port 8001
```

## Tests unitaires et documentation Swagger

- Exécuter la suite de tests isolée (base SQLite en mémoire, sans toucher à `booking-api/booking.db`) :

```bash
cd validation-service
pytest
```

- Tester manuellement l'API dans Swagger UI : **`http://localhost:8001/docs`**.

## Contrat HTTP

| Méthode & Route | Corps / Entrée | Code | Réponse JSON | Effet en base |
| --- | --- | --- | --- | --- |
| `GET /health` | — | `200` | `{"status": "ok"}` | Aucun |
| `POST /validate/` | `{"qr_token": "..."}` | `200` | `{"result": "VALID"}` | Billet passé à `USED` (`validated_at` UTC), ajout dans `validations` (`SUCCESS`) |
| `POST /validate/` | `{"qr_token": "..."}` | `409` | `{"result": "ALREADY USED"}` | Ajout dans `validations` (`REJECTED`, avec `ticket_id`) |
| `POST /validate/` | `{"qr_token": "..."}` | `404` | `{"result": "NOT FOUND"}` | Ajout dans `validations` (`REJECTED`, `ticket_id` nul) |
| `POST /validate/` | Champ manquant, vide, > 64 car. ou champ inconnu | `422` | Erreur de validation FastAPI | Aucune écriture |

## Limites connues

- **SQLite partagé** : le partage d'un fichier `.db` entre deux services ne fonctionne qu'en local sur une même machine ; l'utilisation de **PostgreSQL** via `DATABASE_URL` est prévue pour le déploiement distribué.
- **Concurrence** : les tests automatisés couvrent uniquement des requêtes séquentielles. La protection contre une double validation simultanée repose sur l'`UPDATE` conditionnel atomique (`WHERE qr_token = ... AND status = 'VALID'`), et n'a pas encore fait l'objet de tests de charge.
