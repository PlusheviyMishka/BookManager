import os

import psycopg2
from psycopg2.extras import RealDictCursor
from flask import g


def connect():
    return psycopg2.connect(
        user="book_app",
        password=os.environ["APP_DB_PASSWORD"],
        connect_timeout=3,
    )


def rows(statement, params=None):
    """Один самостоятельный запрос в рамках HTTP-запроса."""
    with g.db, g.db.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(statement, params)
        return cur.fetchall() if cur.description else []


def one(statement, params=None):
    result = rows(statement, params)
    return result[0] if result else None
