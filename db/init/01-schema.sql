-- Schema of the QR ticketing database (PostgreSQL).
-- Runs once, when the postgres volume is empty.
-- Names match the SQLAlchemy models of booking-api and validation-service.

CREATE TABLE IF NOT EXISTS bookings (
    id             SERIAL PRIMARY KEY,
    passenger_name VARCHAR(100) NOT NULL,
    departure      VARCHAR(100) NOT NULL,
    destination    VARCHAR(100) NOT NULL,
    created_at     TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS tickets (
    id           SERIAL PRIMARY KEY,
    booking_id   INTEGER     NOT NULL UNIQUE REFERENCES bookings (id) ON DELETE CASCADE,
    qr_token     VARCHAR(64) NOT NULL,
    status       VARCHAR(20) NOT NULL DEFAULT 'VALID',
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    validated_at TIMESTAMPTZ,
    CONSTRAINT tickets_qr_token_key UNIQUE (qr_token),
    CONSTRAINT tickets_status_check CHECK (status IN ('VALID', 'USED')),
    CONSTRAINT tickets_used_has_date CHECK (status = 'VALID' OR validated_at IS NOT NULL)
);

-- one row per scan, accepted or not
CREATE TABLE IF NOT EXISTS validations (
    id           SERIAL PRIMARY KEY,
    ticket_id    INTEGER     REFERENCES tickets (id) ON DELETE SET NULL,
    validated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    result       VARCHAR(20) NOT NULL,
    CONSTRAINT validations_result_check CHECK (result IN ('SUCCESS', 'REJECTED'))
);

CREATE INDEX IF NOT EXISTS idx_validations_ticket_id    ON validations (ticket_id);
CREATE INDEX IF NOT EXISTS idx_validations_validated_at ON validations (validated_at);

-- safety net: a ticket can have only one SUCCESS in the log
CREATE UNIQUE INDEX IF NOT EXISTS uq_validations_one_success
    ON validations (ticket_id)
    WHERE result = 'SUCCESS';