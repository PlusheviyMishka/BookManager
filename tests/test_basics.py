import io

from psycopg2 import errors

from init_db import ROOT, initialize, migrate, prepare
from receiving import receive, csv_rows
from tests.support import DatabaseTest


class Catalog(DatabaseTest):
    def test_crud(self):
        """Создаём жанр, читаем, переименовываем и удаляем."""
        rows = self.query("INSERT INTO genres (name) VALUES ('Детектив') RETURNING id")
        genre_id = rows[0][0]
        read = "SELECT name FROM genres WHERE id = %s"
        self.assertEqual(self.query(read, (genre_id,)), [("Детектив",)])

        self.query("UPDATE genres SET name = 'Исторический детектив' WHERE id = %s", (genre_id,))
        self.assertEqual(self.query(read, (genre_id,)), [("Исторический детектив",)])

        self.query("DELETE FROM genres WHERE id = %s", (genre_id,))
        self.assertEqual(self.query(read, (genre_id,)), [])

    def test_constraints(self):
        """Для каждой ошибки проверяем конкретное ограничение PostgreSQL."""
        cases = [
            ("UPDATE editions SET stock = -1 WHERE id = 1", errors.CheckViolation, "editions_stock_check"),
            ("UPDATE editions SET isbn = '9785000000008' WHERE id = 1", errors.CheckViolation, "editions_isbn_check"),
            ("INSERT INTO work_authors VALUES (1, 1)", errors.UniqueViolation, "work_authors_pkey"),
            ("INSERT INTO order_items VALUES (604, 1, 1, 700)", errors.UniqueViolation, "order_items_pkey"),
            ("DELETE FROM suppliers WHERE id = 1", errors.ForeignKeyViolation, "receipts_supplier_id_fkey"),
            ("UPDATE orders SET status = 'issued' WHERE id = 604", errors.CheckViolation, "order_completion"),
        ]
        for statement, error, rule in cases:
            with self.subTest(rule=rule):
                with self.assertRaises(error) as failure:
                    with self.owner, self.owner.cursor() as cur:
                        cur.execute(statement)
                self.assertEqual(failure.exception.diag.constraint_name, rule)

    def test_permissions(self):
        """У роли приложения нет права напрямую исправлять остаток и очищать аудит."""
        with self.assertRaises(errors.InsufficientPrivilege):
            self.query("UPDATE editions SET stock = 100 WHERE id = 1")
        with self.assertRaises(errors.InsufficientPrivilege):
            self.query("DELETE FROM audit_log")

    def test_demo(self):
        """Повторный запуск оставляет 1391 операционную строку без дублей."""
        initialize(self.owner)
        state = self.snapshot()
        counts = [len(state[t]) for t in ("receipts", "receipt_items", "orders", "order_items")]
        self.assertEqual(counts, [31, 151, 604, 605])


class Receiving(DatabaseTest):
    def test_csv(self):
        """Поставка из CSV создаёт один документ, две строки и увеличивает остатки."""
        with (ROOT / "fixtures/receipt.csv").open(encoding="utf-8-sig", newline="") as file:
            number = receive(self.db, 1, 2, csv_rows(file))
        self.assertEqual(self.query(
            "SELECT employee_id, supplier_id FROM receipts WHERE id = %s", (number,)
        ), [(1, 2)])
        self.assertEqual(self.query(
            "SELECT edition_id, quantity FROM receipt_items WHERE receipt_id = %s ORDER BY edition_id",
            (number,),
        ), [(1, 2), (3, 3)])
        self.assertEqual(self.balance(1), (7, 2, 5))
        self.assertEqual(self.balance(3), (93, 1, 92))

    def test_rollback(self):
        """Ошибка третьей строки CSV отменяет первую позицию, документ и запись аудита."""
        before = self.snapshot()
        for bad_row in ("0000000000000;2", "9785000000021;0", "9785000000007;5", "oops"):
            with self.subTest(line=bad_row):
                file = io.StringIO("isbn;quantity\n9785000000007;1\n" + bad_row)
                with self.assertRaisesRegex(ValueError, "Строка 3"):
                    receive(self.db, 1, 2, csv_rows(file))
                self.assertEqual(self.snapshot(), before)


class Migration(DatabaseTest):
    install = False

    def test_phone(self):
        """Миграция сохраняет старый заказ и добавляет ему пустой телефон."""
        with self.owner, self.owner.cursor() as cur:
            prepare(cur)
        migrate(self.owner, ROOT / "sql/001_schema.sql")
        with self.owner, self.owner.cursor() as cur:
            cur.execute("INSERT INTO employees (name) VALUES ('Продавец')")
            cur.execute("""
                INSERT INTO orders (created_by, customer_name, expires_at, status)
                VALUES (1, 'Нина', now() + interval '1 day', 'reserved')
                RETURNING *
            """)
            before = cur.fetchone()
        migrate(self.owner, ROOT / "sql/002_phone.sql")
        migrate(self.owner, ROOT / "sql/002_phone.sql")
        with self.owner, self.owner.cursor() as cur:
            cur.execute("SELECT * FROM orders")
            self.assertEqual(cur.fetchall(), [before + (None,)])
