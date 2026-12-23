from datetime import date, timedelta
from pathlib import Path

from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from database import one, rows

reports = Blueprint("reports", __name__, url_prefix="/reports")
QUERIES = Path(__file__).parent / "queries"
REPORTS = {
    "revenue": ("Выручка по дням", ["Дата", "Выручка, ₽"]),
    "monthly": ("Динамика по месяцам", ["Месяц", "Продано, шт.", "Выручка, ₽", "Прошлый месяц, ₽", "Изменение, ₽"]),
    "rating": ("Рейтинг", ["Месяц", "ISBN", "Название", "Продано, шт.", "Место"]),
    "threshold": ("Популярные книги", ["ISBN", "Название", "Продано, шт.", "Свободно сейчас"]),
    "unsold": ("Без продаж", ["ISBN", "Название"]),
    "staff": ("Сотрудники", ["Сотрудник", "Выдано заказов", "Продано, шт.", "Выручка, ₽", "Поставок", "Принято, шт."]),
}


@reports.before_request
def admin_only():
    if g.user["role"] != "admin":
        return render_template("error.html", message="Отчёты доступны только администратору."), 403


@reports.post("/refresh")
def refresh():
    one("SELECT refresh_monthly_sales()")
    flash("Итоги по месяцам обновлены.")
    return redirect(url_for("reports.index", report="monthly",
                            start=request.form.get("start"), end=request.form.get("end")))


def period(monthly):
    today = one("SELECT current_date AS today")["today"]
    # В форме обе границы включены. В SQL правая граница — начало следующего дня или месяца.
    if monthly:
        start = request.args.get("start") or (today - timedelta(days=180)).strftime("%Y-%m")
        end = request.args.get("end") or today.strftime("%Y-%m")
        first = date.fromisoformat(start + "-01")
        stop = (date.fromisoformat(end + "-01") + timedelta(days=32)).replace(day=1)
    else:
        start = request.args.get("start") or (today - timedelta(days=29)).isoformat()
        end = request.args.get("end") or today.isoformat()
        first = date.fromisoformat(start)
        stop = date.fromisoformat(end) + timedelta(days=1)
    if first >= stop:
        raise ValueError
    return start, end, first, stop


@reports.get("")
def index():
    key = request.args.get("report", "revenue")
    if key not in REPORTS:
        return render_template("error.html", message="Отчёт не найден."), 404
    try:
        start, end, first, stop = period(key == "monthly")
        minimum = int(request.args.get("minimum", "5"))
        if not 1 <= minimum <= 2147483647:
            raise ValueError
    except (ValueError, OverflowError):
        return render_template("error.html", message="Проверьте даты и минимальное число продаж."), 400

    page = max(1, min(1_000_000, request.args.get("page", 1, type=int)))
    params = [first, stop]
    filters = {"report": key, "start": start, "end": end}
    if key == "staff":
        params += [first, stop]
    if key == "threshold":
        params.append(minimum)
        filters["minimum"] = minimum

    statement = (QUERIES / f"{key}.sql").read_text(encoding="utf-8").strip().removesuffix(";")
    docs = rows(statement + " LIMIT 11 OFFSET %s", params + [(page - 1) * 10])
    refreshed = None
    if key == "monthly":
        refreshed = one("SELECT refreshed_at FROM monthly_sales LIMIT 1")
    return render_template("reports.html", reports=REPORTS, key=key, docs=docs, page=page,
                           filters=filters, minimum=minimum, refreshed=refreshed)
