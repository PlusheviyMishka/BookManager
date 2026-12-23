-- Администратор магазина работает через Flask. Схемой БД управляет только setup.
GRANT SELECT, INSERT (employee_id, login, password_hash, role), UPDATE (active)
ON accounts TO book_app;
GRANT INSERT (name) ON employees TO book_app;
