-- Группировка по произведению исключает дубли изданий с несколькими авторами.
WITH writers AS (
    SELECT wa.work_id, string_agg(a.name, ', ' ORDER BY a.name) AS authors
    FROM work_authors wa JOIN authors a ON a.id = wa.author_id
    GROUP BY wa.work_id
)
SELECT e.id, w.title, wr.authors, e.isbn, e.publisher, e.publication_year,
       e.shelf, e.price, a.stock, a.reserved, a.available,
       count(*) OVER () AS total
FROM editions e
JOIN works w ON w.id = e.work_id
LEFT JOIN writers wr ON wr.work_id = w.id
JOIN availability a ON a.edition_id = e.id
WHERE e.active = %(active)s
  AND (strpos(replace(lower(w.title), 'ё', 'е'), %(q)s) > 0
       OR strpos(replace(lower(wr.authors), 'ё', 'е'), %(q)s) > 0
       OR e.isbn = %(isbn)s)
  AND (%(stock)s IN ('all', 'archived')
       OR (%(stock)s = 'free' AND a.available > 0)
       OR (%(stock)s = 'empty' AND a.available = 0))
ORDER BY {order}, e.id
LIMIT %(limit)s OFFSET %(offset)s;
