from decimal import Decimal, InvalidOperation

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from psycopg2 import errors

from database import one, rows

management = Blueprint("management", __name__, url_prefix="/admin")
DIRECTORIES = {"authors": "Авторы", "genres": "Жанры", "suppliers": "Поставщики", "works": "Произведения"}


@management.before_request
def admin_only():
    if g.user["role"] != "admin":
        return render_template("error.html", message="Раздел доступен только администратору."), 403


def page_number():
    return max(1, min(1_000_000, request.args.get("page", 1, type=int)))


@management.route("/edition/new", methods=["GET", "POST"])
@management.route("/edition/<int:number>", methods=["GET", "POST"])
def edition(number=None):
    book = one("SELECT * FROM editions WHERE id = %s", (number,)) if number else None
    if number is not None and not book:
        abort(404)
    if request.method == "POST":
        action = request.form.get("action")
        try:
            with g.db, g.db.cursor() as cur:
                cur.execute("SELECT set_config('app.employee_id', %s, true)", (str(g.user["id"]),))
                if book and action == "delete":
                    cur.execute("DELETE FROM editions WHERE id = %s", (number,))
                    message = "Издание удалено."
                elif book and action == "archive":
                    cur.execute("UPDATE editions SET active = %s WHERE id = %s", (not book["active"], number))
                    message = "Издание снято с продажи." if book["active"] else "Издание возвращено в каталог."
                else:
                    values = edition_fields()
                    if book:
                        cur.execute("""
                            UPDATE editions SET work_id = %s, isbn = %s, publisher = %s,
                                publication_year = %s, shelf = %s, price = %s WHERE id = %s
                        """, values + (number,))
                    else:
                        cur.execute("""
                            INSERT INTO editions (work_id, isbn, publisher, publication_year, shelf, price)
                            VALUES (%s, %s, %s, %s, %s, %s)
                        """, values)
                    message = "Издание сохранено."
            flash(message)
            return redirect(url_for("catalog"))
        except ValueError as exc:
            flash(str(exc), "error")
        except InvalidOperation:
            flash("Проверьте цену, например 450,50.", "error")
        except errors.CheckViolation:
            flash("Проверьте ISBN-13, включая последнюю контрольную цифру.", "error")
        except errors.UniqueViolation:
            flash("Этот ISBN уже есть в каталоге.", "error")
        except errors.ForeignKeyViolation:
            flash("Издание входит в документы. Его можно снять с продажи." if action == "delete"
                  else "Выберите существующее произведение.", "error")

    works = rows("SELECT id, title FROM works ORDER BY title, id")
    values = book or {"work_id": request.args.get("work", type=int)}
    if request.method == "POST" and "isbn" in request.form:
        values = request.form
    return render_template("edition.html", book=book, values=values, works=works)


def edition_fields():
    form = request.form
    work = form.get("work_id", type=int)
    isbn = form.get("isbn", "").strip().replace("-", "").replace(" ", "")
    publisher = form.get("publisher", "").strip()
    year = form.get("publication_year", type=int)
    price = Decimal(form.get("price", "").strip().replace(",", "."))
    if not (work and 1 <= work <= 2147483647 and publisher and year and 1 <= year <= 9999
            and price.is_finite() and 0 <= price < 10**10 and price == price.quantize(Decimal("0.01"))):
        raise ValueError("Проверьте произведение, издательство, год и цену. Для цены допустимы две цифры после запятой.")
    if len(isbn) != 13:
        raise ValueError("ISBN должен содержать 13 цифр.")
    return work, isbn, publisher, year, form.get("shelf", "").strip() or None, price


def save_work(cur, number, title):
    """Произведение и его связи сохраняем вместе."""
    values = (title, request.form.get("description", "").strip() or None)
    if number:
        cur.execute("UPDATE works SET title = %s, description = %s WHERE id = %s", values + (number,))
        if cur.rowcount != 1:
            abort(404)
        cur.execute("DELETE FROM work_authors WHERE work_id = %s", (number,))
        cur.execute("DELETE FROM work_genres WHERE work_id = %s", (number,))
    else:
        cur.execute("INSERT INTO works (title, description) VALUES (%s, %s) RETURNING id", values)
        number = cur.fetchone()[0]
    for author in request.form.getlist("authors"):
        cur.execute("INSERT INTO work_authors VALUES (%s, %s)", (number, int(author)))
    for genre in request.form.getlist("genres"):
        cur.execute("INSERT INTO work_genres VALUES (%s, %s)", (number, int(genre)))
    return number


@management.route("/directory/<kind>", methods=["GET", "POST"])
def directory(kind):
    # В SQL подставляются только четыре известных имени таблиц. Значения идут через %s.
    if kind not in DIRECTORIES:
        abort(404)
    number = request.values.get("id", type=int)
    if number is not None and not 1 <= number <= 2147483647:
        abort(400)
    if request.method == "POST":
        try:
            with g.db, g.db.cursor() as cur:
                name = request.form.get("name", "").strip()
                if number and request.form.get("action") == "delete":
                    cur.execute(f"DELETE FROM {kind} WHERE id = %s", (number,))
                elif not name or len(name) > 250:
                    raise ValueError
                elif kind == "works":
                    save_work(cur, number, name)
                elif number:
                    cur.execute(f"UPDATE {kind} SET name = %s WHERE id = %s", (name, number))
                else:
                    cur.execute(f"INSERT INTO {kind} (name) VALUES (%s)", (name,))
            flash("Изменения сохранены.")
        except (ValueError, errors.NumericValueOutOfRange):
            flash("Проверьте название и выбранные значения.", "error")
        except errors.UniqueViolation:
            flash("Такая запись уже существует.", "error")
        except errors.ForeignKeyViolation:
            flash("Проверьте связи. Нельзя удалить запись, на которую ссылаются другие таблицы.", "error")
        return redirect(url_for("management.directory", kind=kind))

    q = request.args.get("q", "").strip()
    page = page_number()
    field = "title" if kind == "works" else "name"
    docs = rows(f"""
        SELECT id, {field} AS label FROM {kind} WHERE strpos(lower({field}), lower(%s)) > 0
        ORDER BY {field}, id LIMIT 11 OFFSET %s
    """, (q, (page - 1) * 10))
    current = one(f"SELECT * FROM {kind} WHERE id = %s", (number,)) if number else None
    if number and not current:
        abort(404)
    choices = {}
    if kind == "works":
        choices["authors"] = rows("""
            SELECT a.id, a.name, w.work_id IS NOT NULL AS selected FROM authors a
            LEFT JOIN work_authors w ON a.id = w.author_id AND w.work_id = %s ORDER BY a.name, a.id
        """, (number,))
        choices["genres"] = rows("""
            SELECT g.id, g.name, w.work_id IS NOT NULL AS selected FROM genres g
            LEFT JOIN work_genres w ON g.id = w.genre_id AND w.work_id = %s ORDER BY g.name
        """, (number,))
    return render_template("directory.html", kind=kind, directories=DIRECTORIES, docs=docs,
                           current=current, choices=choices, page=page, filters={"q": q, "kind": kind})


@management.get("/audit")
def audit():
    page = page_number()
    entity = request.args.get("entity", "")
    number = request.args.get("number", "").strip()
    docs = rows("""
        SELECT l.*, e.name FROM audit_log l JOIN employees e ON e.id = l.employee_id
        WHERE (%s = '' OR l.table_name = %s) AND (%s = '' OR l.record_id::text = %s)
        ORDER BY l.id DESC LIMIT 11 OFFSET %s
    """, (entity, entity, number, number, (page - 1) * 10))
    for event in docs:
        before = event["old_data"] or {}
        after = event["new_data"] or {}
        event["changes"] = [(key, before.get(key), after.get(key))
                            for key in sorted(before.keys() | after.keys())
                            if before.get(key) != after.get(key)]
    return render_template("audit.html", docs=docs, page=page, filters={"entity": entity, "number": number})
