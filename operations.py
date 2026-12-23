import csv
import io
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from flask import Blueprint, abort, flash, g, redirect, render_template, request, session, url_for
from psycopg2 import errors

from database import one, rows
from receiving import csv_rows, receive

operations = Blueprint("ops", __name__)
QUERIES = Path(__file__).parent / "queries"
STATES = {"issued": "Выдан", "cancelled": "Отменён", "reserved": "В резерве", "expired": "Просрочен"}


def suppliers():
    return rows("SELECT id, name FROM suppliers ORDER BY name")


def phone_number(value):
    phone = re.sub(r"[ ()-]", "", value)
    if not phone:
        return None
    if re.fullmatch(r"[78][0-9]{10}", phone):
        phone = "+7" + phone[1:]
    if not re.fullmatch(r"\+[1-9][0-9]{7,14}", phone):
        raise ValueError("Проверьте телефон или оставьте поле пустым.")
    return phone


@operations.post("/cart/add/<int:book>")
def add(book):
    # Корзина не резервирует книги до подтверждения заказа.
    cart = session.get("cart", {})
    if not one("SELECT id FROM editions WHERE id = %s AND active", (book,)):
        abort(404)
    key = str(book)
    cart[key] = cart.get(key, 0) + 1
    session["cart"] = cart
    flash(f"Добавлено в корзину. Экземпляров этого издания — {cart[key]}.")
    return redirect(url_for("catalog", q=request.args.get("q", ""), stock=request.args.get("stock", "all"),
                            sort=request.args.get("sort", "title"), page=request.args.get("page", 1)))


def cart_books():
    cart = session.get("cart", {})
    books = rows("""
        SELECT e.id, w.title, e.isbn, e.price, a.available, e.publisher
        FROM editions e JOIN works w ON w.id = e.work_id
        JOIN availability a ON a.edition_id = e.id
        WHERE e.id = ANY(%s) ORDER BY e.id
    """, ([int(key) for key in cart],))
    for book in books:
        book["qty"] = cart[str(book["id"])]
    return books


def checkout(books, mode):
    employee = g.user["id"]
    if mode == "receipt":
        supplier = request.form.get("supplier", type=int)
        if not supplier:
            raise ValueError("Выберите поставщика.")
        lines = [(n, book["isbn"], book["qty"]) for n, book in enumerate(books, 1)]
        number = receive(g.db, employee, supplier, lines)
        flash(f"Поставка № {number} принята.")
        return redirect(url_for("ops.receipts"))

    buyer = phone = deadline = None
    if mode == "reserve":
        buyer = request.form.get("buyer", "").strip()
        if not 1 <= len(buyer) <= 100:
            raise ValueError("Укажите имя покупателя.")
        phone = phone_number(request.form.get("phone", ""))
        if request.form.get("deadline"):
            try:
                local = datetime.strptime(request.form["deadline"], "%Y-%m-%dT%H:%M")
                deadline = local.replace(tzinfo=ZoneInfo("Europe/Moscow"))
            except ValueError:
                raise ValueError("Проверьте дату и время выдачи.") from None
    elif mode != "sale":
        raise ValueError("Выберите операцию.")

    ids = [book["id"] for book in books]
    amounts = [book["qty"] for book in books]
    result = one("SELECT place_order(%s, %s, %s, %s, %s, %s) AS id",
                 (employee, ids, amounts, buyer, phone, deadline))
    flash("Книги отложены." if buyer else "Продажа оформлена.")
    return redirect(url_for("ops.order", number=result["id"]))


@operations.route("/cart", methods=["GET", "POST"])
def cart():
    books = cart_books()
    if request.method == "POST":
        remove = request.form.get("remove", type=int)
        if remove:
            updated = session.get("cart", {})
            updated.pop(str(remove), None)
            session["cart"] = updated
            return redirect(url_for("ops.cart"))
        try:
            if not books or len(books) != len(session["cart"]):
                raise ValueError("Проверьте состав корзины.")
            for book in books:
                qty = request.form.get(f"qty_{book['id']}", type=int)
                if not qty or not 1 <= qty <= 2_147_483_647:
                    raise ValueError("Укажите целое положительное количество.")
                book["qty"] = qty
            session["cart"] = {str(b["id"]): b["qty"] for b in books}
            response = checkout(books, request.form.get("mode"))
            session.pop("cart")
            return response
        except ValueError as exc:
            flash(str(exc), "error")
        except errors.RaiseException as exc:
            flash(exc.diag.message_primary, "error")
        except errors.ForeignKeyViolation:
            flash("Проверьте поставщика.", "error")
    return render_template("cart.html", books=books, suppliers=suppliers())


@operations.get("/orders")
def orders():
    page = max(1, min(request.args.get("page", 1, type=int), 1_000_000))
    q = request.args.get("q", "").strip()
    book = request.args.get("book", "").strip()
    active = request.args.get("state") != "all"
    docs = rows((QUERIES / "orders.sql").read_text(encoding="utf-8"), {
        "q": q.lower().lstrip("№").strip(), "digits": re.sub(r"\D", "", q),
        "book": book.lower(), "active": active, "offset": (page - 1) * 10,
    })
    return render_template("orders.html", docs=docs, page=page, states=STATES, active=active,
                           filters={"q": q, "book": book, "state": "active" if active else "all"})


@operations.get("/orders/<int:number>")
def order(number):
    doc = one("""
        SELECT o.*, c.name AS creator, f.name AS finisher,
               CASE WHEN o.status = 'reserved' AND o.expires_at <= clock_timestamp()
                    THEN 'expired' ELSE o.status END AS state
        FROM orders o JOIN employees c ON c.id = o.created_by
        LEFT JOIN employees f ON f.id = o.closed_by WHERE o.id = %s
    """, (number,))
    if not doc:
        abort(404)
    lines = rows("""
        SELECT w.title, e.isbn, e.shelf, i.quantity, i.unit_price, i.unit_price * i.quantity AS amount
        FROM order_items i JOIN editions e ON e.id = i.edition_id
        JOIN works w ON w.id = e.work_id WHERE i.order_id = %s ORDER BY e.id
    """, (number,))
    return render_template("order.html", doc=doc, lines=lines, states=STATES)


@operations.post("/orders/<int:number>/finish")
def finish(number):
    result = request.form.get("result")
    if result not in ("issued", "cancelled"):
        abort(400)
    try:
        one("SELECT finish_order(%s, %s, %s)", (g.user["id"], number, result))
        flash("Заказ выдан." if result == "issued" else "Резерв отменён.")
    except errors.RaiseException as exc:
        flash(exc.diag.message_primary, "error")
    return redirect(url_for("ops.order", number=number))


@operations.route("/receipts", methods=["GET", "POST"])
def receipts():
    if request.method == "POST":
        supplier = request.form.get("supplier", type=int)
        file = request.files.get("file")
        try:
            if not supplier or not file:
                raise ValueError("Выберите поставщика и файл.")
            source = io.TextIOWrapper(file.stream, encoding="utf-8-sig", newline="")
            number = receive(g.db, g.user["id"], supplier, csv_rows(source))
            flash(f"Поставка № {number} принята.")
        except (UnicodeError, csv.Error):
            flash("Проверьте кодировку UTF-8 и разделители в CSV.", "error")
        except ValueError as exc:
            flash(str(exc), "error")
        except errors.ForeignKeyViolation:
            flash("Проверьте поставщика.", "error")
        return redirect(url_for("ops.receipts"))

    page = max(1, min(request.args.get("page", 1, type=int), 1_000_000))
    isbn = request.args.get("isbn", "").strip().replace("-", "").replace(" ", "")
    docs = rows((QUERIES / "receipts.sql").read_text(encoding="utf-8"),
                {"isbn": isbn, "offset": (page - 1) * 10})
    return render_template("receipts.html", docs=docs, page=page, suppliers=suppliers(),
                           filters={"isbn": isbn})
