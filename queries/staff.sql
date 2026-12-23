-- Без раздельной группировки каждая продажа повторилась бы для каждой поставки.
WITH sales AS (
    SELECT o.closed_by, count(DISTINCT o.id) AS documents,
           sum(i.quantity) AS sold, sum(i.quantity * i.unit_price) AS revenue
    FROM orders o JOIN order_items i ON i.order_id = o.id
    WHERE o.status = 'issued' AND o.closed_at >= %s AND o.closed_at < %s
    GROUP BY o.closed_by
), supplies AS (
    SELECT r.employee_id, count(DISTINCT r.id) AS deliveries, sum(i.quantity) AS received
    FROM receipts r JOIN receipt_items i ON i.receipt_id = r.id
    WHERE r.received_at >= %s AND r.received_at < %s
    GROUP BY r.employee_id
)
SELECT e.name, coalesce(s.documents, 0) AS documents, coalesce(s.sold, 0) AS sold,
       coalesce(s.revenue, 0) AS revenue, coalesce(p.deliveries, 0) AS deliveries,
       coalesce(p.received, 0) AS received
FROM employees e
LEFT JOIN sales s ON s.closed_by = e.id
LEFT JOIN supplies p ON p.employee_id = e.id
ORDER BY revenue DESC, e.name, e.id;
