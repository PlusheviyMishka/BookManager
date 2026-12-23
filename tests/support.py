"""Подготовка отдельной базы для каждого теста. Рабочая БД не используется."""
import os
import unittest
from uuid import uuid4

import psycopg2
from psycopg2 import sql

from init_db import initialize


def connect(database, admin=False):
    return psycopg2.connect(
        dbname=database,
        user="postgres" if admin else "book_app",
        password=os.environ["DB_ADMIN_PASSWORD" if admin else "APP_DB_PASSWORD"],
        options="-c statement_timeout=10000",
    )


class DatabaseTest(unittest.TestCase):
    demo = True
    install = True

    def setUp(self):
        self.name_of_db = "test_bookmanager_" + uuid4().hex
        target = sql.Identifier(self.name_of_db)
        admin = connect("postgres", admin=True)
        self.addCleanup(admin.close)
        admin.autocommit = True
        cur = admin.cursor()
        cur.execute(sql.SQL("CREATE DATABASE {}").format(target))
        # unittest вызовет действия в обратном порядке, даже если проверка упала.
        self.addCleanup(cur.execute, sql.SQL("DROP DATABASE {}").format(target))
        self.owner = connect(self.name_of_db, admin=True)
        self.addCleanup(self.owner.close)
        if self.install:
            initialize(self.owner, demo=self.demo)
            self.db = connect(self.name_of_db)
            self.addCleanup(self.db.close)

    def query(self, statement, params=None):
        """Выполнить один запрос с правами приложения и вернуть все строки."""
        with self.db, self.db.cursor() as cur:
            cur.execute(statement, params)
            return cur.fetchall() if cur.description else []

    def balance(self, book):
        return self.query(
            "SELECT stock, reserved, available FROM availability WHERE edition_id = %s",
            (book,),
        )[0]

    def snapshot(self):
        """Сравниваем сами записи, включая цены, состав документов и аудит."""
        state = {}
        with self.owner, self.owner.cursor() as cur:
            for table in ("editions", "orders", "order_items", "receipts", "receipt_items", "audit_log"):
                cur.execute(sql.SQL("SELECT * FROM {} ORDER BY 1, 2").format(sql.Identifier(table)))
                state[table] = cur.fetchall()
        return state
