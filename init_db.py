"""Запуск от владельца базы. Каждая миграция выполняется одной транзакцией."""
import os
from contextlib import closing
from pathlib import Path

import psycopg2
from werkzeug.security import generate_password_hash

ROOT = Path(__file__).parent


def prepare(cur):
    cur.execute("SELECT 1 FROM pg_roles WHERE rolname = 'book_app'")
    if cur.fetchone() is None:
        cur.execute("CREATE ROLE book_app LOGIN PASSWORD %s", (os.environ["APP_DB_PASSWORD"],))
    cur.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
    cur.execute("CREATE SCHEMA IF NOT EXISTS setup")
    cur.execute("CREATE TABLE IF NOT EXISTS setup.migrations (name text PRIMARY KEY)")


def migrate(conn, file):
    with conn, conn.cursor() as cur:
        cur.execute("SELECT 1 FROM setup.migrations WHERE name = %s", (file.name,))
        if cur.fetchone():
            return
        cur.execute(file.read_text(encoding="utf-8"))
        cur.execute("INSERT INTO setup.migrations VALUES (%s)", (file.name,))
    if __name__ == "__main__":
        print("Применён", file.name)


def initialize(conn, demo=True):
    with conn, conn.cursor() as cur:
        prepare(cur)
    for file in sorted((ROOT / "sql").glob("*.sql")):
        migrate(conn, file)
        if demo and file.name == "002_phone.sql":
            migrate(conn, ROOT / "fixtures" / "demo.sql")


def demo_accounts(conn):
    """Создаём вход для двух сотрудников из demo.sql только при первой настройке."""
    with conn, conn.cursor() as cur:
        for employee, login, name in [(1, "admin", "ADMIN_PASSWORD"), (2, "seller", "SELLER_PASSWORD")]:
            cur.execute("SELECT 1 FROM accounts WHERE employee_id = %s", (employee,))
            if not cur.fetchone():
                cur.execute("""
                    INSERT INTO accounts (employee_id, login, password_hash, role)
                    VALUES (%s, %s, %s, %s)
                """, (employee, login, generate_password_hash(os.environ[name]), login))


if __name__ == "__main__":
    with closing(psycopg2.connect(user="postgres", password=os.environ["DB_ADMIN_PASSWORD"])) as db:
        initialize(db)
        demo_accounts(db)
        print("База готова")
