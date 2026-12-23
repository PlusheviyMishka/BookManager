"""Запросы к Flask идут в отдельную базу, подготовленную DatabaseTest."""
import os
from unittest.mock import patch

from app import app
from tests.support import DatabaseTest
from init_db import demo_accounts


class WebTest(DatabaseTest):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.dict(os.environ, PGDATABASE=self.name_of_db))
        demo_accounts(self.owner)
        self.client = app.test_client()

    def post(self, url, data=None, client=None):
        client = client or self.client
        with client.session_transaction() as state:
            token = state["csrf"]
        return client.post(url, data={"csrf": token, **(data or {})}, follow_redirects=True)

    def login(self, role="seller", client=None):
        client = client or self.client
        client.get("/login")
        response = self.post("/login", {
            "login": role, "password": os.environ[role.upper() + "_PASSWORD"]
        }, client)
        self.assertIn("Каталог книг", response.get_data(as_text=True))


class WebCatalog(WebTest):
    def setUp(self):
        super().setUp()
        self.login()

    def catalog(self, **params):
        response = self.client.get("/", query_string=params)
        self.assertEqual(response.status_code, 200)
        return response.get_data(as_text=True)

    def test_isbn_and_stock(self):
        """Резерв одной книги уменьшает доступность на странице с трёх до двух."""
        html = self.catalog(q="978-5-00000-000-7")
        self.assertIn("Мастер и Маргарита", html)
        self.assertNotIn("9785000000014", html)
        self.assertIn('class="qty">3</strong>', html)

        self.query("SELECT place_order(1, ARRAY[1], ARRAY[1], 'Анна')")
        html = self.catalog(q="9785000000007")
        self.assertIn('class="qty">2</strong>', html)
        self.assertIn('data-label="В магазине">5</td>', html)

    def test_author(self):
        """У издания с двумя авторами одна строка. Поиск понимает е и ё."""
        html = self.catalog(q="борис струГАЦКИЙ")
        self.assertEqual(html.count('<div class="book">'), 1)
        self.assertIn("<strong>Пикник на обочине</strong>", html)
        self.assertIn("Аркадий Стругацкий", html)
        self.assertIn("Преступление и наказание", self.catalog(q="Федор"))

    def test_filter_and_sort(self):
        """Фильтр исключает недоступную книгу, а сортировка меняет порядок цен."""
        html = self.catalog(stock="empty")
        self.assertIn("9785000000069", html)
        self.assertNotIn("9785000000007", html)
        for sort, first, last in [
            ("price", "9785000000007", "9785000000014"),
            ("-price", "9785000000014", "9785000000007"),
        ]:
            html = self.catalog(q="мастер", sort=sort)
            self.assertLess(html.index(first), html.index(last))

    def test_pages(self):
        """Все семь ISBN встречаются по одному разу на двух страницах."""
        first = self.catalog()
        second = self.catalog(page=2)
        self.assertIn("1–5 из 7", first)
        self.assertIn("6–7 из 7", second)
        for isbn, in self.query("SELECT isbn FROM editions"):
            self.assertEqual((first + second).count(isbn), 1)

    def test_empty_and_bad_input(self):
        """Пустой результат и ошибочные параметры обрабатываются без сбоя."""
        self.assertIn("Книг не найдено", self.catalog(q="неизвестное название"))
        self.assertNotIn("<script>", self.catalog(q="<script>"))
        self.assertEqual(self.client.get("/?sort=other").status_code, 400)
        self.assertEqual(self.client.get("/?page=-2").status_code, 400)
