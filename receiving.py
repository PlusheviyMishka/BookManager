"""Общий приём поставки для ручного ввода и файла CSV."""
import csv

import psycopg2


def csv_rows(file):
    reader = csv.reader(file, delimiter=";", strict=True)
    if next(reader, None) != ["isbn", "quantity"]:
        raise ValueError("Нужен заголовок isbn;quantity")

    for line, row in enumerate(reader, start=2):
        if len(row) != 2:
            raise ValueError(f"Строка {line}. Ожидаются ISBN и количество")
        isbn, quantity = (value.strip() for value in row)
        if not quantity.isascii() or not quantity.isdigit() or len(quantity) > 10:
            raise ValueError(f"Строка {line}. Укажите целое количество")
        yield line, isbn, int(quantity)


def receive(conn, employee_id, supplier_id, rows):
    # Один контекст соединения на весь документ. Выход с ошибкой вызывает ROLLBACK.
    with conn, conn.cursor() as cur:
        cur.execute("SELECT set_config('app.employee_id', %s, true)", (str(employee_id),))
        cur.execute(
            "INSERT INTO receipts (employee_id, supplier_id) VALUES (%s, %s) RETURNING id",
            (employee_id, supplier_id),
        )
        receipt_id = cur.fetchone()[0]
        seen = set()
        for line, isbn, qty in rows:
            if not 1 <= qty <= 2147483647:
                raise ValueError(f"Строка {line}. Недопустимое количество")
            if isbn in seen:
                raise ValueError(f"Строка {line}. ISBN повторяется в поставке")
            seen.add(isbn)
            try:
                cur.execute("SELECT receive_item(%s, %s, %s)", (receipt_id, isbn, qty))
            except psycopg2.errors.RaiseException as error:
                raise ValueError(f"Строка {line}. {error.diag.message_primary}") from error
            except psycopg2.errors.NumericValueOutOfRange as error:
                raise ValueError(f"Строка {line}. Слишком большой остаток") from error
        if not seen:
            raise ValueError("В поставке нет книг")
    return receipt_id
