from psycopg2.errors import RaiseException

from tests.support import DatabaseTest


class Orders(DatabaseTest):
    def test_reserve_and_issue(self):
        """Бронь меняет доступность, выдача уменьшает физический остаток."""
        self.assertEqual(self.balance(1), (5, 2, 3))
        rows = self.query("SELECT place_order(1, ARRAY[1,3], ARRAY[2,1], 'Олег')")
        number = rows[0][0]
        self.assertEqual(self.balance(1), (5, 4, 1))
        self.assertEqual(self.balance(3), (90, 2, 88))
        self.assertEqual(self.query(
            "SELECT edition_id, quantity, unit_price FROM order_items WHERE order_id = %s ORDER BY edition_id",
            (number,),
        ), [(1, 2, 700), (3, 1, 400)])

        self.query("SELECT finish_order(2, %s, 'issued')", (number,))
        self.assertEqual(self.balance(1), (3, 2, 1))
        self.assertEqual(self.balance(3), (89, 1, 88))
        self.assertEqual(self.query(
            "SELECT status, created_by, closed_by FROM orders WHERE id = %s", (number,)
        ), [('issued', 1, 2)])
        with self.assertRaisesRegex(RaiseException, "Активный резерв не найден"):
            self.query("SELECT finish_order(2, %s, 'issued')", (number,))
        self.assertEqual(self.balance(1), (3, 2, 1))

    def test_cancel(self):
        """При отмене оба издания снова доступны."""
        self.query("SELECT finish_order(1, 604, 'cancelled')")
        self.assertEqual(self.balance(1), (5, 0, 5))
        self.assertEqual(self.balance(3), (90, 0, 90))
        with self.assertRaisesRegex(RaiseException, "Активный резерв не найден"):
            self.query("SELECT finish_order(1, 604, 'issued')")

    def test_expired(self):
        """Вчерашний резерв не занимает книги, выдать его нельзя."""
        self.assertEqual(self.query("SELECT id FROM pickup_queue"), [(604,)])
        self.assertEqual(self.balance(1), (5, 2, 3))
        with self.assertRaisesRegex(RaiseException, "Срок резерва истёк"):
            self.query("SELECT finish_order(1, 602, 'issued')")

    def test_sale_and_audit(self):
        """Продажа последних свободных книг сохраняет резерв другого покупателя."""
        self.query("SELECT place_order(2, ARRAY[1], ARRAY[3])")
        self.assertEqual(self.balance(1), (2, 2, 0))
        with self.owner, self.owner.cursor() as cur:
            cur.execute("""
                SELECT employee_id, table_name, action, old_data->>'stock', new_data->>'stock'
                FROM audit_log ORDER BY id
            """)
            self.assertEqual(cur.fetchall(), [
                (2, "orders", "INSERT", None, None),
                (2, "editions", "UPDATE", "5", "2"),
            ])
        with self.assertRaisesRegex(RaiseException, "доступно в количестве 0"):
            self.query("SELECT place_order(2, ARRAY[1], ARRAY[1])")

    def test_rollback(self):
        """Не хватает второй книги. Первая должна остаться свободной."""
        self.assertEqual(self.balance(1), (5, 2, 3))
        self.assertEqual(self.balance(7), (0, 0, 0))
        before = self.snapshot()

        with self.assertRaisesRegex(RaiseException, "Издание 7 доступно в количестве 0"):
            self.query("SELECT place_order(1, ARRAY[1,7], ARRAY[1,1], 'Анна')")

        # Снимок читается через отдельное подключение.
        self.assertEqual(self.balance(1), (5, 2, 3))
        self.assertEqual(self.snapshot(), before)

    def test_sale_rollback(self):
        """Ошибка второй строки отменяет даже уже выполненное списание первой."""
        before = self.snapshot()
        with self.assertRaisesRegex(RaiseException, "Издание 7 доступно в количестве 0"):
            self.query("SELECT place_order(1, ARRAY[1,7], ARRAY[1,1])")
        self.assertEqual(self.snapshot(), before)
