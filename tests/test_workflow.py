import io
from secrets import token_urlsafe

from app import app
from tests.test_web import WebTest


class Staff(WebTest):
    def test_access(self):
        """До входа нужен пароль. Продавцу закрыт раздел сотрудников даже при прямом POST."""
        self.assertEqual(self.client.get("/").location, "/login")
        self.client.get("/login")
        bad = self.post("/login", {"login": "admin", "password": "ошибка"})
        self.assertIn("Неверный логин", bad.get_data(as_text=True))
        self.login()
        self.assertEqual(self.client.get("/staff").status_code, 403)
        self.assertEqual(self.post("/staff", {"action": "toggle", "employee": 1}).status_code, 403)
        self.assertEqual(self.client.post("/cart/add/1").status_code, 400)
        self.post("/logout")
        self.assertEqual(self.client.get("/orders").location, "/login")

    def test_account(self):
        """Логин уникален. Отключение блокирует уже вошедшего сотрудника."""
        self.login("admin")
        data = {"name": "Мария", "login": "maria", "password": token_urlsafe(), "role": "seller"}
        self.post("/staff", data)
        self.assertIn("уже занят", self.post("/staff", data).get_data(as_text=True))
        self.assertEqual(self.query("SELECT count(*) FROM employees"), [(3,)])
        other = app.test_client()
        other.get("/login")
        self.post("/login", data, other)
        self.assertEqual(other.get("/").status_code, 200)
        self.post("/staff", {"action": "toggle", "employee": 3})
        self.assertEqual(other.get("/").location, "/login")
        self.post("/staff", {"action": "toggle", "employee": 1})
        self.assertEqual(self.client.get("/staff").status_code, 200)


class Counter(WebTest):
    def setUp(self):
        super().setUp()
        self.login()

    def test_reserve_and_find(self):
        """Из двух активных заказов на имя Анны выбираем один по книге, выдаём другим сотрудником."""
        self.post("/cart/add/1")
        self.post("/cart/add/4")
        response = self.post("/cart", {"mode": "reserve", "qty_1": 1, "qty_4": 2, "buyer": "Анна"})
        self.assertIn("Заказ № 605", response.get_data(as_text=True))
        self.assertEqual(self.balance(1), (5, 3, 2))
        self.assertEqual(self.query("SELECT phone, created_by FROM orders WHERE id=605"), [(None, 2)])
        self.post("/logout")
        self.login("admin")
        found = self.client.get("/orders", query_string={"q": "Анна", "book": "Война"}).get_data(as_text=True)
        self.assertIn("Мастер и Маргарита × 1", found)
        self.assertIn("№ 605", found)
        self.assertNotIn("№ 604", found)
        self.assertIn("№ 605", self.client.get("/orders?q=605").get_data(as_text=True))
        self.post("/orders/605/finish", {"result": "issued"})
        self.assertEqual(self.balance(1), (4, 2, 2))
        self.assertEqual(self.query("SELECT closed_by FROM orders WHERE id=605"), [(1,)])
        self.post("/orders/605/finish", {"result": "issued"})
        self.assertEqual(self.balance(1), (4, 2, 2))

    def test_cancel(self):
        """Телефон нормализуется, отмена освобождает книгу."""
        self.post("/cart/add/1")
        self.post("/cart", {"mode": "reserve", "qty_1": 1, "buyer": "Анна", "phone": "8 (999) 123-45-67"})
        self.assertIn("№ 605", self.client.get("/orders?q=79991234567").get_data(as_text=True))
        self.post("/orders/605/finish", {"result": "cancelled"})
        self.assertEqual(self.balance(1), (5, 2, 3))

    def test_deadline(self):
        """Истёкшую бронь нельзя выдать. Срок нового заказа задаётся по Москве."""
        expired = self.client.get("/orders/602").get_data(as_text=True)
        self.assertIn("Просрочен", expired)
        self.assertNotIn("Выдать заказ", expired)
        denied = self.post("/orders/602/finish", {"result": "issued"})
        self.assertIn("Срок резерва истёк", denied.get_data(as_text=True))
        self.assertEqual(self.balance(1), (5, 2, 3))
        self.post("/cart/add/1")
        form = {"mode": "reserve", "qty_1": 1, "buyer": "Иван", "deadline": "2001-01-01T10:00"}
        self.assertIn("Проверьте имя и срок", self.post("/cart", form).get_data(as_text=True))
        tomorrow = self.query("SELECT current_date + 1")[0][0]
        form["deadline"] = f"{tomorrow}T18:30"
        result = self.post("/cart", form)
        self.assertIn("18:30 МСК", result.get_data(as_text=True))
        self.assertEqual(self.balance(1), (5, 3, 2))

    def test_shortage(self):
        """При нехватке товара сообщение возвращается в корзину, заказ не создаётся."""
        self.post("/cart/add/1")
        self.post("/cart/add/7")
        before = self.snapshot()
        result = self.post("/cart", {"mode": "reserve", "qty_1": 1, "qty_7": 1, "buyer": "Роман"})
        self.assertIn("доступно в количестве 0", result.get_data(as_text=True))
        self.assertEqual(self.snapshot(), before)
        self.post("/cart", {"remove": 7})
        self.post("/cart", {"mode": "sale", "qty_1": 2})
        self.assertEqual(self.balance(1), (3, 2, 1))

    def test_supply(self):
        """Поставка вручную, ошибочный CSV с откатом и успешный импорт."""
        self.post("/cart/add/7")
        self.post("/cart", {"mode": "receipt", "qty_7": 3, "supplier": 1})
        self.assertEqual(self.balance(7), (3, 0, 3))
        before = self.snapshot()
        data = b"isbn;quantity\n9785000000069;1\n"
        bad = io.BytesIO(data + b"oops;4\n")
        response = self.post("/receipts", {"supplier": 1, "file": (bad, "test.csv")})
        self.assertIn("Строка 3", response.get_data(as_text=True))
        self.assertEqual(self.snapshot(), before)
        self.post("/receipts", {"supplier": 1, "file": (io.BytesIO(data), "test.csv")})
        self.assertEqual(self.balance(7), (4, 0, 4))
        self.assertIn("Рассказы", self.client.get("/receipts?isbn=9785000000069").get_data(as_text=True))
