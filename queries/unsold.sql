-- Издания без продаж за выбранное время, включая ни разу не проданные.
SELECT e.isbn, w.title
FROM editions e JOIN works w ON w.id = e.work_id
WHERE e.active AND NOT EXISTS (
    SELECT 1 FROM order_items i JOIN orders o ON o.id = i.order_id
    WHERE i.edition_id = e.id AND o.status = 'issued'
      AND o.closed_at >= %s AND o.closed_at < %s
)
ORDER BY e.isbn;
