-- Schema for the QR ticketing database (PostgreSQL).
-- Postgres runs every file in /docker-entrypoint-initdb.d once, the first time
-- the data volume is empty. If the volume already has data this file is skipped.
--
-- Table and column names match the SQLAlchemy models of booking-api and
-- validation-service. Those services also call create_all() on startup, but
-- create_all skips tables that already exist, so the constraints below stay.

CREATE TABLE IF NOT EXISTS bookings (
    id             SERIAL PRIMARY KEY,
    passenger_name VARCHAR(100) NOT NULL,
    departure      VARCHAR(100) NOT NULL,
    destination    VARCHAR(100) NOT NULL,
    created_at     TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS tickets (
    id           SERIAL PRIMARY KEY,
    -- one ticket per booking (same as unique=True in the model)
    booking_id   INTEGER     NOT NULL UNIQUE REFERENCES bookings (id) ON DELETE CASCADE,
    qr_token     VARCHAR(64) NOT NULL,
    status       VARCHAR(20) NOT NULL DEFAULT 'VALID',
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    validated_at TIMESTAMPTZ,
    -- the unique constraint also creates the index used when a QR code is scanned
    CONSTRAINT tickets_qr_token_key UNIQUE (qr_token),
    CONSTRAINT tickets_status_check CHECK (status IN ('VALID', 'USED')),
    -- a used ticket must say when it was used
    CONSTRAINT tickets_used_has_date CHECK (status = 'VALID' OR validated_at IS NOT NULL)
);

-- every validation attempt is logged here, accepted or not
CREATE TABLE IF NOT EXISTS validations (
    id           SERIAL PRIMARY KEY,
    -- NULL when the scanned token does not match any ticket
    ticket_id    INTEGER     REFERENCES tickets (id) ON DELETE SET NULL,
    validated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    result       VARCHAR(20) NOT NULL,
    CONSTRAINT validations_result_check CHECK (result IN ('SUCCESS', 'REJECTED'))
);

CREATE INDEX IF NOT EXISTS idx_validations_ticket_id    ON validations (ticket_id);
CREATE INDEX IF NOT EXISTS idx_validations_validated_at ON validations (validated_at);

-- Second safety net: a ticket can have only one SUCCESS row in the log.
-- Even if some code forgets the "AND status = 'VALID'" check, the database
-- will refuse a second accepted validation for the same ticket.
CREATE UNIQUE INDEX IF NOT EXISTS uq_validations_one_success
    ON validations (ticket_id)
    WHERE result = 'SUCCESS';
