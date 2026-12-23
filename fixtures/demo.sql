-- Демонстрационная база. ISBN и сведения об изданиях учебные.
INSERT INTO employees (name) VALUES ('Ирина Волкова'), ('Олег Орлов');
INSERT INTO suppliers (name) VALUES ('Книжные поставки'), ('Северная книга');
INSERT INTO authors (name) VALUES
    ('Михаил Булгаков'), ('Лев Толстой'), ('Аркадий Стругацкий'),
    ('Борис Стругацкий'), ('Фёдор Достоевский'), ('Антон Чехов');
INSERT INTO genres (name) VALUES ('Роман'), ('Фантастика'), ('Повесть'), ('Рассказы');
INSERT INTO works (title) VALUES
    ('Мастер и Маргарита'), ('Собачье сердце'), ('Война и мир'),
    ('Пикник на обочине'), ('Преступление и наказание'), ('Рассказы');
INSERT INTO work_authors VALUES (1,1), (2,1), (3,2), (4,3), (4,4), (5,5), (6,6);
INSERT INTO work_genres VALUES (1,1), (1,2), (2,3), (3,1), (4,2), (4,3), (5,1), (6,4);

INSERT INTO editions (work_id, isbn, publisher, publication_year, shelf, price) VALUES
    (1, '9785000000007', 'АСТ', 2025, 'А1', 700),
    (1, '9785000000014', 'Эксмо', 2024, 'А1', 750),
    (2, '9785000000021', 'АСТ', 2023, 'А2', 400),
    (3, '9785000000038', 'Азбука', 2022, 'А3', 950),
    (4, '9785000000045', 'АСТ', 2025, 'Б1', 550),
    (5, '9785000000052', 'Эксмо', 2024, 'А4', 590),
    (6, '9785000000069', 'Азбука', 2025, 'А5', 390);

-- За 30 недель поступили 30 поставок по 5 разных изданий.
INSERT INTO receipts (supplier_id, employee_id, received_at)
SELECT 1 + n % 2, 1 + n % 2, current_date - 210 + n * 7 + time '09:00'
FROM generate_series(0, 29) AS n;

INSERT INTO receipt_items (receipt_id, edition_id, quantity)
SELECT r.id, e.id, 6 + (r.id + e.id) % 3
FROM receipts r CROSS JOIN editions e
WHERE e.id BETWEEN 2 AND 6;

-- За те же недели прошли 600 продаж. До первой поставки продаж нет.
INSERT INTO orders (created_by, created_at, status, closed_by, closed_at)
SELECT 1 + n % 2, moment, 'issued', 1 + n % 2, moment
FROM (
    SELECT n, current_date - 210 + (n / 20) * 7 + (n % 20) / 3
              + time '11:00' + (n % 3) * interval '3 hours' AS moment
    FROM generate_series(0, 599) AS n
) AS sales;

INSERT INTO order_items (order_id, edition_id, quantity, unit_price)
SELECT o.id, e.id, 1, e.price
FROM orders o JOIN editions e ON e.id = 2 + o.id % 5;

-- Издание 1 для демонстрации в DBeaver. Пришло 6, выдано 1, забронировано 2.
INSERT INTO receipts (supplier_id, employee_id, received_at)
VALUES (1, 2, now() - interval '10 days');
INSERT INTO receipt_items VALUES (31, 1, 6);

INSERT INTO orders (created_by, created_at, status, customer_name, expires_at, closed_by, closed_at) VALUES
    (1, now() - interval '8 days', 'issued', 'Анна', now() - interval '5 days', 2, now() - interval '7 days'),
    (2, now() - interval '6 days', 'reserved', 'Павел', now() - interval '3 days', NULL, NULL),
    (1, now() - interval '4 days', 'cancelled', 'Анна', now() - interval '1 day', 1, now() - interval '3 days'),
    (2, now(), 'reserved', 'Анна', now() + interval '3 days', NULL, NULL);
INSERT INTO order_items VALUES
    (601, 1, 1, 500), (602, 1, 2, 500), (603, 1, 1, 700),
    (604, 1, 2, 700), (604, 3, 1, 400);

-- Единовременный расчёт начального остатка по истории.
UPDATE editions e
SET stock = (
    SELECT coalesce(sum(quantity), 0) FROM receipt_items WHERE edition_id = e.id
) - (
    SELECT coalesce(sum(i.quantity), 0)
    FROM order_items i JOIN orders o ON o.id = i.order_id
    WHERE i.edition_id = e.id AND o.status = 'issued'
);
