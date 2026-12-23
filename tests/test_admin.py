from tests.test_web import WebTest


class Admin(WebTest):
    def test_denied(self):
        """Продавец не видит журнал и отчёты, не может редактировать каталог."""
        self.login()
        for path in ("/admin/audit", "/admin/directory/works", "/admin/edition/1",
                     "/?stock=archived", "/reports"):
            self.assertEqual(self.client.get(path).status_code, 403)
        self.assertEqual(self.post("/admin/edition/1", {"action": "archive"}).status_code, 403)
        self.assertEqual(self.post("/reports/refresh").status_code, 403)
        self.assertEqual(self.query("SELECT active FROM editions WHERE id = 1"), [(True,)])

    def test_edition(self):
        """Новое издание начинает с нуля, изменение цены фиксируется, удаление доступно."""
        self.login("admin")
        values = {"work_id": 1, "isbn": "9785000000076", "publisher": "Азбука",
                  "publication_year": 2025, "shelf": "Б2", "price": "450,50", "stock": 100}
        response = self.post("/admin/edition/new", values)
        self.assertIn("Издание сохранено", response.get_data(as_text=True))
        number, stock = self.query("SELECT id, stock FROM editions WHERE isbn = '9785000000076'")[0]
        self.assertEqual(stock, 0)
        page = f"/admin/edition/{number}"
        self.assertIn("450.50", self.client.get(page).get_data(as_text=True))
        self.post(page, {**values, "price": "600"})
        self.assertEqual(self.query("SELECT price FROM editions WHERE id = %s", (number,)), [(600,)])
        journal = self.client.get(f"/admin/audit?entity=editions&number={number}").get_data(as_text=True)
        for text in ("Ирина Волкова", "Цена", "450.5", "600"):
            self.assertIn(text, journal)
        self.post(page, {"action": "delete"})
        self.assertEqual(self.client.get(page).status_code, 404)

    def test_history(self):
        """Издание с историей нельзя удалить, но его можно убрать с продажи и вернуть."""
        self.login("admin")
        response = self.post("/admin/edition/1", {"action": "delete"})
        self.assertIn("входит в документы", response.get_data(as_text=True))
        self.post("/admin/edition/1", {"action": "archive"})
        self.assertNotIn("9785000000007", self.client.get("/").get_data(as_text=True))
        self.assertIn("9785000000007", self.client.get("/?stock=archived").get_data(as_text=True))
        self.post("/admin/edition/1", {"action": "archive"})
        self.assertIn("9785000000007", self.client.get("/").get_data(as_text=True))
        self.assertEqual(self.query("SELECT unit_price FROM order_items WHERE order_id=601"), [(500,)])

    def test_validation(self):
        """Ошибочный ISBN, повтор и отрицательная цена не создают издание."""
        self.login("admin")
        data = {"work_id": 1, "isbn": "9785000000007", "publisher": "АСТ",
                "publication_year": 2025, "price": 555}
        before = self.snapshot()
        for change, expected in [({"isbn": "9785000000075"}, "контрольную цифру"),
                                 ({}, "уже есть"), ({"price": -1}, "цену")]:
            result = self.post("/admin/edition/new", {**data, **change})
            self.assertIn(expected, result.get_data(as_text=True))
        self.assertEqual(self.snapshot(), before)

    def test_work(self):
        """Связи с авторами и жанрами сохраняются и откатываются вместе с произведением."""
        self.login("admin")
        page = "/admin/directory/works"
        self.post(page, {"name": "Понедельник начинается в субботу", "authors": [3, 4], "genres": [2]})
        number = self.query("SELECT id FROM works WHERE title LIKE 'Понедельник%'")[0][0]
        self.post(page, {"id": number, "name": "Ошибка", "authors": [3, 99999]})
        self.assertEqual(self.query("SELECT author_id FROM work_authors WHERE work_id=%s ORDER BY 1",
                                    (number,)), [(3,), (4,)])
        self.assertEqual(self.query("SELECT genre_id FROM work_genres WHERE work_id=%s", (number,)), [(2,)])
        self.post(page, {"id": number, "name": "Новое название", "authors": [3]})
        self.assertIn("Новое название", self.client.get(page).get_data(as_text=True))
        self.post(page, {"id": number, "action": "delete"})
        self.assertEqual(self.query("SELECT * FROM work_authors WHERE work_id=%s", (number,)), [])

    def test_directories(self):
        """Создание, переименование и удаление записей трёх справочников."""
        self.login("admin")
        for kind in ("authors", "genres", "suppliers"):
            page = "/admin/directory/" + kind
            self.post(page, {"name": "Пример"})
            number = self.query(f"SELECT id FROM {kind} WHERE name = 'Пример'")[0][0]
            self.post(page, {"id": number, "name": "Изменено"})
            self.assertIn("Изменено", self.client.get(page).get_data(as_text=True))
            self.post(page, {"id": number, "action": "delete"})
            self.assertNotIn("Изменено", self.client.get(page).get_data(as_text=True))

    def test_reports(self):
        """Итоги по месяцам меняются после обновления. Входят продажа и выданный резерв."""
        self.login("admin")
        for report in ("revenue", "rating", "unsold", "monthly", "threshold", "staff"):
            self.assertEqual(self.client.get("/reports?report=" + report).status_code, 200)
        self.assertEqual(self.client.get("/reports?start=2025-03-01&end=2025-02-01").status_code, 400)
        total = "SELECT sum(revenue) FROM monthly_sales"
        before = self.query(total)[0][0]
        self.query("SELECT place_order(1, ARRAY[1], ARRAY[1])")
        self.query("SELECT finish_order(1, 604, 'issued')")
        self.assertEqual(self.query(total)[0][0], before)
        response = self.post("/reports/refresh", {"start": "2025-01", "end": "2025-12"})
        self.assertIn("Итоги по месяцам обновлены", response.get_data(as_text=True))
        self.assertEqual(self.query(total)[0][0], before + 700 + 2 * 700 + 400)
