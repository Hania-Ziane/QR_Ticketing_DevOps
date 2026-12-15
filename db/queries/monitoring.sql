-- checked before the defense1
-- Numbers for monitoring the ticket validations.
SELECT count(*)                                    AS total_validations,
       count(*) FILTER (WHERE result = 'SUCCESS')  AS accepted,
       count(*) FILTER (WHERE result = 'REJECTED') AS rejected
  FROM validations;

SELECT count(*) AS validations_last_hour
  FROM validations
 WHERE validated_at > now() - interval '1 hour';

SELECT status, count(*) FROM tickets GROUP BY status ORDER BY status;