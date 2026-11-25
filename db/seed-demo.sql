-- Small demo data so we have something to look at (not loaded automatically).
-- Usage: docker compose exec -T postgres psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" < db/seed-demo.sql
INSERT INTO bookings (passenger_name, departure, destination) VALUES
    ('Amine', 'Boumerdes', 'Algiers'),
    ('Sara',  'Algiers',   'Oran'),
    ('Yacine','Tizi Ouzou','Bejaia');

INSERT INTO tickets (booking_id, qr_token)
SELECT id, 'demo-token-' || id FROM bookings
 WHERE id NOT IN (SELECT booking_id FROM tickets);
