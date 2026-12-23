import os
from pathlib import Path

import psycopg2
from flask import Flask, g, render_template, request, url_for, redirect
from auth import auth
from operations import operations
from management import management
from reports import reports
from database import rows

app = Flask(__name__)
app.config.update(SECRET_KEY=os.environ["SECRET_KEY"], SESSION_COOKIE_SAMESITE="Lax",
                  SESSION_COOKIE_NAME="bookmanager", MAX_CONTENT_LENGTH=2 * 1024 * 1024)
app.register_blueprint(auth)
app.register_blueprint(operations)
app.register_blueprint(management)
app.register_blueprint(reports)
PAGE_SIZE = 5
CATALOG_SQL = (Path(__file__).parent / "queries/catalog.sql").read_text(encoding="utf-8")
SORTS = {
    "title": "w.title ASC", "-title": "w.title DESC",
    "price": "e.price ASC", "-price": "e.price DESC",
    "available": "a.available ASC", "-available": "a.available DESC",
}


@app.get("/")
def catalog():
    q = request.args.get("q", "").strip()
    stock = request.args.get("stock", "all")
    sort = request.args.get("sort", "title")
    page = request.args.get("page", 1, type=int)
    if stock == "archived" and g.user["role"] != "admin":
        return render_template("error.html", message="Архив доступен только администратору."), 403
    if stock not in ("all", "free", "empty", "archived") or sort not in SORTS:
        return render_template("error.html", message="Проверьте фильтр и сортировку."), 400
    if len(q) > 150 or "\x00" in q or not 1 <= page <= 1_000_000:
        return render_template("error.html", message="Проверьте запрос и номер страницы."), 400

    params = {
        "q": q.lower().replace("ё", "е"),
        "isbn": q.replace("-", "").replace(" ", ""),
        "active": stock != "archived",
        "stock": stock,
        "limit": PAGE_SIZE,
        "offset": (page - 1) * PAGE_SIZE,
    }
    # В ORDER BY допустимы только выражения из SORTS.
    statement = CATALOG_SQL.format(order=SORTS[sort])
    books = rows(statement, params)

    def link(**changes):
        args = {"q": q, "stock": stock, "sort": sort}
        args.update(changes)
        return url_for("catalog", **args)

    if page > 1 and not books:
        return redirect(link(page=1))

    total = books[0]["total"] if books else 0
    pages = (total + PAGE_SIZE - 1) // PAGE_SIZE

    return render_template(
        "catalog.html", books=books, q=q, stock=stock, sort=sort,
        total=total, page=page, pages=pages, offset=params["offset"], link=link,
    )


@app.errorhandler(psycopg2.Error)
def database_error(error):
    app.logger.exception("Ошибка PostgreSQL")
    return render_template("error.html", message="Не удалось выполнить операцию. Проверьте подключение к базе."), 503
