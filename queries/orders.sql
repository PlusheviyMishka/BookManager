-- EXISTS проверяет наличие книги, сохраняя в результате весь состав заказа.
SELECT o.id, o.customer_name, o.phone, o.created_at, o.expires_at, o.closed_at,
       CASE WHEN o.status = 'reserved' AND o.expires_at <= clock_timestamp()
            THEN 'expired' ELSE o.status END AS state,
       string_agg(w.title || ' × ' || i.quantity, ', ' ORDER BY e.id) AS contents,
       sum(i.quantity * i.unit_price) AS total
FROM orders o
JOIN order_items i ON i.order_id = o.id
JOIN editions e ON e.id = i.edition_id
JOIN works w ON w.id = e.work_id
WHERE (NOT %(active)s OR (o.status = 'reserved' AND o.expires_at > clock_timestamp()))
  AND (%(q)s = '' OR o.id::text = %(q)s OR strpos(lower(o.customer_name), %(q)s) > 0
       OR (length(%(digits)s) >= 7 AND right(o.phone, 10) = right(%(digits)s, 10)))
  AND (%(book)s = '' OR EXISTS (
      SELECT 1 FROM order_items oi JOIN editions ed ON ed.id = oi.edition_id
      JOIN works work ON work.id = ed.work_id
      WHERE oi.order_id = o.id AND (strpos(lower(work.title), %(book)s) > 0 OR ed.isbn = %(book)s)
  ))
GROUP BY o.id
ORDER BY o.id DESC
LIMIT 11 OFFSET %(offset)s;
