import secrets

from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for
from psycopg2.errors import UniqueViolation
from werkzeug.security import check_password_hash, generate_password_hash

from database import connect, one, rows

auth = Blueprint("auth", __name__)


@auth.before_app_request
def current_employee():
    if request.endpoint == "static":
        return
    if request.method == "POST" and (not session.get("csrf") or request.form.get("csrf") != session["csrf"]):
        return render_template("error.html", message="Обновите страницу и повторите действие."), 400
    if any("\x00" in v for v in request.values.values()):
        return render_template("error.html", message="Недопустимый символ в форме."), 400
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)

    g.db = connect()
    g.user = None
    if "employee_id" in session:
        # Каждый запрос проверяет, не отключили ли сотрудника после входа.
        g.user = one("""
            SELECT e.id, e.name, a.role FROM employees e
            JOIN accounts a ON a.employee_id = e.id
            WHERE e.id = %s AND a.active
        """, (session["employee_id"],))
        if not g.user:
            session.clear()
            return redirect(url_for("auth.login"))

    if not g.user and request.endpoint != "auth.login":
        return redirect(url_for("auth.login"))


@auth.teardown_app_request
def close_database(error):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


@auth.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for("catalog"))
    if request.method == "POST":
        login_name = request.form.get("login", "").strip().lower()
        account = one("""
            SELECT employee_id, password_hash FROM accounts
            WHERE login = %s AND active
        """, (login_name,))
        if account and check_password_hash(account["password_hash"], request.form.get("password", "")):
            session.clear()
            session["employee_id"] = account["employee_id"]
            return redirect(url_for("catalog"))
        flash("Неверный логин или пароль. Проверьте данные или обратитесь к администратору.", "error")
    return render_template("login.html")


@auth.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("auth.login"))


@auth.route("/staff", methods=["GET", "POST"])
def staff():
    if g.user["role"] != "admin":
        return render_template("error.html", message="Раздел доступен только администратору."), 403

    if request.method == "POST":
        if request.form.get("action") == "toggle":
            employee = request.form.get("employee", type=int)
            if employee == g.user["id"]:
                flash("Нельзя отключить свою учётную запись.", "error")
            else:
                changed = one("""
                    UPDATE accounts SET active = NOT active
                    WHERE employee_id = %s RETURNING active
                """, (employee,))
                if changed:
                    flash("Доступ включён." if changed["active"] else "Доступ отключён.")
        else:
            name = request.form.get("name", "").strip()
            login_name = request.form.get("login", "").strip().lower()
            password = request.form.get("password", "")
            role = request.form.get("role")
            if not (1 <= len(name) <= 100 and 1 <= len(login_name) <= 40
                    and 8 <= len(password) <= 128 and role in ("seller", "admin")):
                flash("Проверьте имя, логин, роль и длину пароля (8–128 символов).", "error")
            else:
                # При повторном логине откатывается и создание сотрудника.
                try:
                    password_hash = generate_password_hash(password)
                    with g.db, g.db.cursor() as cur:
                        cur.execute("INSERT INTO employees (name) VALUES (%s) RETURNING id", (name,))
                        employee = cur.fetchone()[0]
                        cur.execute("""
                            INSERT INTO accounts (employee_id, login, password_hash, role)
                            VALUES (%s, %s, %s, %s)
                        """, (employee, login_name, password_hash, role))
                    flash("Сотрудник добавлен.")
                except UniqueViolation:
                    flash("Этот логин уже занят.", "error")
        return redirect(url_for("auth.staff"))

    people = rows("""
        SELECT e.id, e.name, a.login, a.role, a.active FROM employees e
        JOIN accounts a ON a.employee_id = e.id ORDER BY e.name, e.id
    """)
    return render_template("staff.html", people=people)
