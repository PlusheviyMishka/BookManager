"""Сравнение планов в одноразовой базе. Запуск из сервиса setup."""
import json
import os
from contextlib import closing
from statistics import median
from uuid import uuid4

import psycopg2
from psycopg2 import sql

from init_db import ROOT, prepare, migrate

SIZE = int(os.getenv("BENCH_SIZE", "60000"))
INDEXES = ROOT / "sql/010_indexes.sql"
RESULTS = ROOT / "results"
EXPLAIN = "EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) "


def owner(database):
    return psycopg2.connect(dbname=database, user="postgres", password=os.environ["DB_ADMIN_PASSWORD"])


def populate(conn):
    with conn, conn.cursor() as cur:
        prepare(cur)
    for file in sorted((ROOT / "sql").glob("*.sql")):
        if file == INDEXES:
            continue
        if file.name == "006_audit.sql":
            with conn, conn.cursor() as cur:
                cur.execute((ROOT / "fixtures/benchmark.sql").read_text(), {"size": SIZE})
        migrate(conn, file)
    with conn, conn.cursor() as cur:
        cur.execute("ANALYZE")
        cur.execute("""
            SELECT (SELECT count(*) FROM orders), (SELECT count(*) FROM order_items),
                   (SELECT count(*) FROM receipts), (SELECT count(*) FROM receipt_items)
        """)
        return cur.fetchone()


def measure(cur, statement, params=None, write=False):
    # Первый прогон прогревает кеш. Из следующих семи выбираем медианный план.
    plans = []
    for _ in range(8):
        if write:
            cur.execute("SAVEPOINT batch")
        cur.execute(EXPLAIN + statement, params)
        plans.append(cur.fetchone()[0][0])
        if write:
            cur.execute("ROLLBACK TO batch")
            cur.execute("RELEASE batch")
    times = [p["Execution Time"] for p in plans[1:]]
    middle = median(times)
    plan = next(p for p in plans[1:] if p["Execution Time"] == middle)
    return {"ms": middle, "times_ms": times, "explain": plan}


def run_phase(conn, queries):
    results, answers = {}, {}
    with conn, conn.cursor() as cur:
        cur.execute("SET LOCAL ROLE book_app")
        for key, params in queries.items():
            statement = (ROOT / f"queries/{key}.sql").read_text()
            cur.execute(statement, params)
            answers[key] = cur.fetchall()
            if not answers[key]:
                raise ValueError(f"Нет данных для {key}")
            results[key] = measure(cur, statement, params)
            results[key]["rows"] = len(answers[key])
        cur.execute("RESET ROLE")
        # Изолируем стоимость обслуживания индекса состава поставки.
        # У копии тот же PK и индексы текущей фазы, без внешних ключей и триггеров.
        cur.execute("CREATE TEMP TABLE sample (LIKE receipt_items INCLUDING ALL) ON COMMIT DROP")
        cur.execute("INSERT INTO sample SELECT * FROM receipt_items")
        results["insert"] = measure(cur, """
            INSERT INTO sample (receipt_id, edition_id, quantity)
            SELECT 10000000 + n, 1 + n % 600, 2 FROM generate_series(1, 1000) n
        """, write=True)
    return results, answers


def benchmark(conn):
    counts = populate(conn)
    with conn, conn.cursor() as cur:
        cur.execute("SELECT isbn FROM editions WHERE id = 1")
        isbn = cur.fetchone()[0]
        cur.execute("SHOW server_version")
        version = cur.fetchone()[0]
    queries = {
        "orders": {"q": "", "active": True, "book": "", "digits": "", "offset": 0},
        "receipts": {"isbn": isbn, "offset": 0},
        "revenue": ["2024-06-01", "2024-06-02"],
    }
    before, first = run_phase(conn, queries)
    migrate(conn, INDEXES)
    after, second = run_phase(conn, queries)
    if first != second:
        raise ValueError("После индексации результаты изменились")
    print("Операционных строк", sum(counts), "· результаты SELECT совпали")
    for key in before:
        print(key, before[key]["ms"], "→", after[key]["ms"], "мс")
    data = {"version": version, "counts": counts, "rows": sum(counts), "parameters": queries,
            "equal": True, "before": before, "after": after}
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "benchmark.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    if SIZE < 42000 or SIZE % 3000:
        raise ValueError("BENCH_SIZE должен быть кратным 3000 и не меньше 42000")
    name = "bench_bookmanager_" + uuid4().hex
    target = sql.Identifier(name)
    with closing(owner("postgres")) as admin, admin.cursor() as cur:
        admin.autocommit = True
        cur.execute(sql.SQL("CREATE DATABASE {}").format(target))
        try:
            with closing(owner(name)) as db:
                benchmark(db)
        finally:
            cur.execute(sql.SQL("DROP DATABASE {}").format(target))
