-- Numbers for monitoring the ticket validations (Student 5 can use these
-- in a Prometheus exporter or just run them with psql).

-- total, accepted and rejected validations since the start
SELECT count(*)                                     AS total_validations,
       count(*) FILTER (WHERE result = 'SUCCESS')   AS accepted,
       count(*) FILTER (WHERE result = 'REJECTED')  AS rejected
  FROM validations;

-- validations in the last hour
SELECT count(*) AS validations_last_hour
  FROM validations
 WHERE validated_at > now() - interval '1 hour';

-- tickets still valid vs already used
SELECT status, count(*) FROM tickets GROUP BY status ORDER BY status;
