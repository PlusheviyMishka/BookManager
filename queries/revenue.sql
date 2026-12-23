-- Цена зафиксирована при оформлении, дата продажи определяется по выдаче.
SELECT o.closed_at::date AS day, sum(i.quantity * i.unit_price) AS revenue
FROM orders o JOIN order_items i ON i.order_id = o.id
WHERE o.status = 'issued' AND o.closed_at >= %s AND o.closed_at < %s
GROUP BY day
ORDER BY day;
