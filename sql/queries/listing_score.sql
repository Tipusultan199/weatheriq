-- Data quality score: each listing starts at 100 and loses 25 / 12 / 5 points per open high / medium / low issue
WITH i AS (
    SELECT listing_id, sum(CASE severity WHEN 'High' THEN 25 WHEN 'Medium' THEN 12 ELSE 5 END) AS lost, count(*) AS issues
    FROM app.listing_issues WHERE status IN ('Open', 'In review') GROUP BY listing_id
)
SELECT l.system, count(*) AS listings, coalesce(sum(i.issues), 0)::integer AS open_issues,
       count(*) FILTER (WHERE i.issues IS NULL) AS clean_listings, avg(greatest(100 - coalesce(i.lost, 0), 0)) AS score
FROM core.listings l LEFT JOIN i USING (listing_id) GROUP BY l.system ORDER BY score;
