from datetime import date

from init_db import ROOT
from tests.support import DatabaseTest


class Reports(DatabaseTest):
    demo = False

    def setUp(self):
        super().setUp()
        with self.owner, self.owner.cursor() as cur:
            cur.execute((ROOT / "fixtures/control.sql").read_text(encoding="utf-8"))

    def january(self, filename):
        statement = (ROOT / "queries" / filename).read_text(encoding="utf-8")
        return self.query(statement, ("2025-01-01", "2025-02-01"))

    def test_revenue(self):
        """Выручка за 1 января равна 2 × 500 + 300, за 2 января — 300."""
        self.assertEqual(self.january("revenue.sql"), [
            (date(2025, 1, 1), 1300),
            (date(2025, 1, 2), 300),
        ])

    def test_rating(self):
        """Продано по два экземпляра. Обе книги занимают первое место."""
        self.assertEqual(self.january("rating.sql"), [
            (date(2025, 1, 1), "9785000000007", "Рассказы", 2, 1),
            (date(2025, 1, 1), "9785000000014", "Стихи", 2, 1),
        ])

    def test_unsold(self):
        """Сказки зарезервировали в январе, но продали только в феврале."""
        self.assertEqual(self.january("unsold.sql"), [("9785000000021", "Сказки")])

    def test_monthly(self):
        """После REFRESH видны продажи. LAG сравнивает каждый месяц с предыдущим, даже пустым."""
        self.assertEqual(self.query("SELECT count(*) FROM monthly_sales"), [(0,)])
        self.query("SELECT refresh_monthly_sales()")
        query = (ROOT / "queries/monthly.sql").read_text(encoding="utf-8")
        self.assertEqual(self.query(query, ("2025-01-01", "2025-04-01")), [
            (date(2025, 1, 1), 4, 1600, 0, 1600),
            (date(2025, 2, 1), 1, 800, 1600, -800),
            (date(2025, 3, 1), 0, 0, 800, -800),
        ])

    def test_threshold(self):
        """Две продажи попадают на границу HAVING, три уже нет."""
        query = (ROOT / "queries/threshold.sql").read_text(encoding="utf-8")
        period = ("2025-01-01", "2025-02-01")
        self.assertEqual(self.query(query, period + (2,)), [
            ("9785000000007", "Рассказы", 2, 0),
            ("9785000000014", "Стихи", 2, 0),
        ])
        self.assertEqual(self.query(query, period + (3,)), [])

    def test_staff(self):
        """Две поставки не умножают выручку, видны сотрудники без операций."""
        with self.owner, self.owner.cursor() as cur:
            cur.execute("INSERT INTO employees (name) VALUES ('Новый сотрудник')")
            cur.execute("INSERT INTO suppliers (name) VALUES ('Склад')")
            cur.execute("""
                INSERT INTO receipts (employee_id, supplier_id, received_at)
                VALUES (1, 1, '2025-01-04'), (1, 1, '2025-01-05')
            """)
            cur.execute("INSERT INTO receipt_items VALUES (1,1,2), (1,2,1), (2,1,3)")
        query = (ROOT / "queries/staff.sql").read_text(encoding="utf-8")
        self.assertEqual(self.query(query, ("2025-01-01", "2025-02-01") * 2), [
            ("Тестовый продавец", 2, 4, 1600, 2, 6),
            ("Новый сотрудник", 0, 0, 0, 0, 0),
        ])
