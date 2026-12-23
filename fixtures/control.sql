-- Три издания для ручной проверки отчётов. Загружаются в пустую тестовую БД.
SET LOCAL app.employee_id = '1';
INSERT INTO employees (name) VALUES ('Тестовый продавец');
INSERT INTO works (title) VALUES ('Рассказы'), ('Стихи'), ('Сказки');
INSERT INTO editions (work_id, isbn, publisher, publication_year, price) VALUES
    (1, '9785000000007', 'АСТ', 2024, 700),
    (2, '9785000000014', 'АСТ', 2024, 300),
    (3, '9785000000021', 'АСТ', 2024, 800);

-- Первая продажа на 1300, вторая на 300. Резерв и февраль в январь не попадают.
INSERT INTO orders (created_by, created_at, status, closed_by, closed_at) VALUES
    (1, '2025-01-01', 'issued', 1, '2025-01-01'),
    (1, '2025-01-02', 'issued', 1, '2025-01-02'),
    (1, '2025-02-01', 'issued', 1, '2025-02-01');
INSERT INTO orders (created_by, created_at, status, customer_name, expires_at)
VALUES (1, '2025-01-10', 'reserved', 'Олег', '2025-01-13');
INSERT INTO order_items VALUES
    (1, 1, 2, 500), (1, 2, 1, 300), (2, 2, 1, 300),
    (3, 3, 1, 800), (4, 3, 3, 800);
