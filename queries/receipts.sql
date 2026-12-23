SELECT r.id, r.received_at, s.name AS supplier, emp.name AS employee,
       sum(i.quantity) AS quantity,
       string_agg(w.title || ' × ' || i.quantity, ', ' ORDER BY e.id) AS contents
FROM receipts r
JOIN employees emp ON emp.id = r.employee_id
JOIN suppliers s ON s.id = r.supplier_id
JOIN receipt_items i ON i.receipt_id = r.id
JOIN editions e ON e.id = i.edition_id
JOIN works w ON w.id = e.work_id
WHERE (%(isbn)s = '' OR e.isbn = %(isbn)s)
GROUP BY r.id, s.id, emp.id
ORDER BY r.id DESC
LIMIT 11 OFFSET %(offset)s;
