-- Validate one ticket by its QR token, in ONE statement.
-- Usage: psql ... -v token=THE_QR_TOKEN -f db/queries/validate_ticket.sql
--
-- The UPDATE only changes a row that is still VALID. Postgres locks that row,
-- so if two scanners send the same token at the same time, the second UPDATE
-- waits, then sees status = 'USED' and changes nothing. Only one can win.
-- The INSERT logs the attempt in the same statement (SUCCESS or REJECTED).
-- validation-service does the same thing with SQLAlchemy (UPDATE then INSERT
-- in one transaction).
WITH used AS (
    UPDATE tickets
       SET status = 'USED', validated_at = now()
     WHERE qr_token = :'token' AND status = 'VALID'
    RETURNING id
), found AS (
    SELECT id FROM tickets WHERE qr_token = :'token'
)
INSERT INTO validations (ticket_id, result)
SELECT COALESCE((SELECT id FROM used), (SELECT id FROM found)),
       CASE WHEN EXISTS (SELECT 1 FROM used) THEN 'SUCCESS' ELSE 'REJECTED' END
RETURNING ticket_id, result, validated_at;
