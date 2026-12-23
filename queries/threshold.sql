SELECT e.isbn, w.title, sum(i.quantity) AS sold, a.available
FROM orders o JOIN order_items i ON i.order_id = o.id
JOIN editions e ON e.id = i.edition_id
JOIN works w ON w.id = e.work_id
JOIN availability a ON a.edition_id = e.id
WHERE o.status = 'issued' AND o.closed_at >= %s AND o.closed_at < %s
GROUP BY e.id, w.title, a.available
HAVING sum(i.quantity) >= %s
ORDER BY sold DESC, e.isbn;
