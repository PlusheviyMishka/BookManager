"""Два подключения к одной тестовой БД изображают двух продавцов."""
from concurrent.futures import ThreadPoolExecutor
from time import monotonic, sleep

from psycopg2.errors import RaiseException

from receiving import receive
from tests.support import DatabaseTest, connect


class Competition(DatabaseTest):
    def setUp(self):
        super().setUp()
        receive(self.db, 1, 1, [(1, "9785000000069", 1)])
        self.assertEqual(self.balance(7), (1, 0, 1))

    def test_without_lock(self):
        """Опыт без защиты. Из-за устаревшего чтения на один экземпляр приходится две брони."""
        # В тестовой БД владелец обходит place_order для воспроизведения двойной брони.
        other = connect(self.name_of_db, admin=True)
        self.addCleanup(other.close)
        with self.owner, other, self.owner.cursor() as a, other.cursor() as b:
            for cur in (a, b):
                cur.execute("SELECT available FROM availability WHERE edition_id = 7")
                self.assertEqual(cur.fetchone(), (1,))
            for seller, cur in enumerate((a, b), start=1):
                cur.execute("SELECT set_config('app.employee_id', %s, true)", (str(seller),))
                cur.execute("""
                    INSERT INTO orders (created_by, status, customer_name, expires_at)
                    VALUES (%s, 'reserved', 'Анна', now() + interval '1 day') RETURNING id
                """, (seller,))
                number = cur.fetchone()[0]
                cur.execute("INSERT INTO order_items VALUES (%s, 7, 1, 390)", (number,))
        self.assertEqual(self.balance(7), (1, 2, -1))

    def compete(self, first, rollback=False, sale=False):
        second = connect(self.name_of_db)
        self.addCleanup(second.close)
        reserve = "SELECT place_order(%s, ARRAY[7], ARRAY[1], 'Анна')"
        sell = "SELECT place_order(%s, ARRAY[7], ARRAY[1])"

        def second_attempt():
            with second, second.cursor() as cur:
                cur.execute(sell if sale else reserve, (3 - first,))

        # Первая транзакция держит строку editions до явного COMMIT или ROLLBACK.
        with self.db.cursor() as cur:
            cur.execute(reserve, (first,))

        with ThreadPoolExecutor(max_workers=1) as pool:
            attempt = pool.submit(second_attempt)
            try:
                # Третье соединение наблюдает за реальной блокировкой в PostgreSQL.
                with self.owner, self.owner.cursor() as observer:
                    limit = monotonic() + 5
                    while monotonic() < limit:
                        observer.execute("SELECT pg_blocking_pids(%s)", (second.get_backend_pid(),))
                        if self.db.get_backend_pid() in observer.fetchone()[0]:
                            break
                        sleep(0.02)
                    else:
                        self.fail("Второй продавец не дождался блокировки строки")

                if rollback:
                    self.db.rollback()
                    attempt.result(timeout=5)
                else:
                    self.db.commit()
                    with self.assertRaisesRegex(RaiseException, "доступно в количестве 0"):
                        attempt.result(timeout=5)
            finally:
                self.db.rollback()  # Освобождает блокировку и при сбое самой проверки.

        self.assertEqual(self.balance(7), (1, 1, 0))
        self.assertEqual(self.query("""
            SELECT q.created_by FROM pickup_queue q JOIN order_items i ON i.order_id = q.id
            WHERE i.edition_id = 7
        """), [(3 - first if rollback else first,)])

    def test_commit(self):
        """После COMMIT первый получает книгу, второй получает отказ."""
        self.compete(first=1)

    def test_reverse(self):
        """Если первым пришёл другой продавец, двойного резерва тоже нет."""
        self.compete(first=2)

    def test_rollback(self):
        """После ROLLBACK первого продавца резерв второго проходит."""
        self.compete(first=1, rollback=True)

    def test_sale(self):
        """Нельзя продать последний экземпляр, пока его бронирует другой продавец."""
        self.compete(first=1, sale=True)
