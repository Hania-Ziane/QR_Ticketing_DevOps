-- Demo data (not loaded automatically).
INSERT INTO bookings (passenger_name, departure, destination) VALUES
    ('Amine',  'Boumerdes',  'Algiers'),
    ('Sara',   'Algiers',    'Oran'),
    ('Yacine', 'Tizi Ouzou', 'Bejaia');

INSERT INTO tickets (booking_id, qr_token)
SELECT id, 'demo-token-' || id FROM bookings
 WHERE id NOT IN (SELECT booking_id FROM tickets);