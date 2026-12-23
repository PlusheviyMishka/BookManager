-- Выполняется только в отдельной БД. До аудита загружаем историю магазина.
INSERT INTO employees (name) VALUES ('Ирина'), ('Олег');
INSERT INTO suppliers (name) VALUES ('Северная книга'), ('Книжные поставки');
INSERT INTO works (title) SELECT 'Книга ' || n FROM generate_series(1, 600) AS n;

-- Учебные ISBN с вычисленной контрольной цифрой.
WITH codes AS (
    SELECT id, '9785' || lpad(id::text, 8, '0') AS code FROM works
)
INSERT INTO editions (work_id, isbn, publisher, publication_year, price)
SELECT id, code || ((10 - sum(substr(code, k, 1)::int * CASE WHEN k %% 2 = 1 THEN 1 ELSE 3 END) %% 10) %% 10),
       'Книга', 2024, 300 + id
FROM codes CROSS JOIN generate_series(1,12) AS k
GROUP BY id, code ORDER BY id;

INSERT INTO receipts (supplier_id, employee_id, received_at)
SELECT 1 + n %% 2, 1 + n %% 2, date '2024-01-01' + (n %% 28)
FROM generate_series(1, %(size)s / 5) AS n;
INSERT INTO receipt_items (receipt_id, edition_id, quantity)
SELECT id, 1 + (id - 1) %% 600, 10 FROM receipts;

-- По 100 заказов за рабочий день. Каждый 500-й заказ остаётся открытым.
WITH history AS (
    SELECT n, 1 + n %% 2 AS seller,
           date '2024-02-01' + ((n - 1) / 100) + time '09:00' + (n %% 100) * interval '5 minutes' AS moment
    FROM generate_series(1, %(size)s) AS n
)
INSERT INTO orders (created_by, created_at, status, closed_by, closed_at, customer_name, expires_at)
SELECT seller,
       CASE WHEN n %% 500 = 0 THEN now() ELSE moment END,
       CASE WHEN n %% 500 = 0 THEN 'reserved' ELSE 'issued' END,
       CASE WHEN n %% 500 <> 0 THEN seller END,
       CASE WHEN n %% 500 <> 0 THEN moment END,
       CASE WHEN n %% 500 = 0 THEN 'Покупатель ' || n END,
       CASE WHEN n %% 500 = 0 THEN now() + interval '3 days' END
FROM history ORDER BY n;

INSERT INTO order_items (order_id, edition_id, quantity, unit_price)
SELECT o.id, e.id, 1, e.price FROM orders o JOIN editions e ON e.id = 1 + (o.id - 1) %% 600;
UPDATE editions SET stock = %(size)s / 600;
-- Выдачи списаны, открытые резервы ещё физически в магазине.
UPDATE editions e SET stock = stock + r.qty
FROM (SELECT i.edition_id, count(*) AS qty
      FROM order_items i JOIN orders o ON o.id = i.order_id
      WHERE o.status = 'reserved' GROUP BY i.edition_id) r
WHERE e.id = r.edition_id;
