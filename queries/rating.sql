WITH sales AS (
    SELECT date_trunc('month', o.closed_at)::date AS month, i.edition_id,
           sum(i.quantity) AS sold
    FROM orders o JOIN order_items i ON i.order_id = o.id
    WHERE o.status = 'issued' AND o.closed_at >= %s AND o.closed_at < %s
    GROUP BY month, i.edition_id
), places AS (
    SELECT month, edition_id, sold,
           rank() OVER (PARTITION BY month ORDER BY sold DESC) AS position
    FROM sales
)
SELECT p.month, e.isbn, w.title, p.sold, p.position
FROM places p JOIN editions e ON e.id = p.edition_id
JOIN works w ON w.id = e.work_id
ORDER BY p.month, p.position, e.isbn;
