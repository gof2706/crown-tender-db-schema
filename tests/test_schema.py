import datetime as dt
from pathlib import Path

import psycopg2
import pytest

QUERIES_DIR = Path(__file__).resolve().parent.parent / "queries"


def _insert_company(cur, name, inn):
    cur.execute(
        "INSERT INTO companies (name, inn) VALUES (%s, %s) RETURNING id;",
        (name, inn),
    )
    return cur.fetchone()[0]


def _insert_tender(cur, title, customer_id, budget, status="closed"):
    cur.execute(
        """
        INSERT INTO tenders (title, customer_company_id, budget, status, published_at)
        VALUES (%s, %s, %s, %s, now())
        RETURNING id;
        """,
        (title, customer_id, budget, status),
    )
    return cur.fetchone()[0]


def _insert_lot(cur, tender_id, title, category, starting_price):
    cur.execute(
        """
        INSERT INTO lots (tender_id, title, category, starting_price)
        VALUES (%s, %s, %s, %s)
        RETURNING id;
        """,
        (tender_id, title, category, starting_price),
    )
    return cur.fetchone()[0]


def _insert_bid(cur, lot_id, company_id, amount):
    cur.execute(
        "INSERT INTO bids (lot_id, company_id, amount) VALUES (%s, %s, %s) RETURNING id;",
        (lot_id, company_id, amount),
    )
    return cur.fetchone()[0]


def _insert_contractor(cur, lot_id, company_id, bid_id, contract_number, amount, signed_at):
    cur.execute(
        """
        INSERT INTO contractors
            (lot_id, company_id, winning_bid_id, contract_number, contract_amount, contract_signed_at)
        VALUES (%s, %s, %s, %s, %s, %s);
        """,
        (lot_id, company_id, bid_id, contract_number, amount, signed_at),
    )


def test_schema_applies_cleanly(conn):
    """Схема накатывается без ошибок и таблицы видны в information_schema."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT table_name FROM information_schema.tables
            WHERE table_schema = 'public'
            ORDER BY table_name;
            """
        )
        tables = {row[0] for row in cur.fetchall()}
    assert tables == {"bids", "companies", "contractors", "lots", "tenders"}


def test_fk_violation_is_rejected(conn):
    """Внешний ключ действительно защищает от ссылок на несуществующие записи."""
    with conn.cursor() as cur:
        with pytest.raises(psycopg2.errors.ForeignKeyViolation):
            cur.execute(
                "INSERT INTO tenders (title, customer_company_id, budget) VALUES (%s, %s, %s);",
                ("Несуществующий заказчик", 999999, 1000),
            )
    conn.rollback()


def test_unique_inn_constraint(conn):
    """У двух компаний не может быть одинакового ИНН."""
    with conn.cursor() as cur:
        _insert_company(cur, "ООО Ромашка", "7701234567")
        with pytest.raises(psycopg2.errors.UniqueViolation):
            _insert_company(cur, "ООО Ромашка Дубль", "7701234567")
    conn.rollback()


def _seed_analytics_fixture(cur):
    """
    Данные для проверки обоих аналитических запросов:

    - Компания A выиграла лот L1 (категория IT) 10 дней назад — попадает и в 30, и в 90 дней.
    - Компания B выиграла лот L2 (категория IT) 5 дней назад — тоже попадает в оба окна.
    - Компания C выиграла лот L3 (категория Construction) 40 дней назад —
      попадает только в окно 90 дней, поэтому не должна быть в топ-3 за последний месяц,
      и не попадёт во второй запрос из-за HAVING count >= 2 (единственный контракт в категории).
    - Компания D участвовала, но ничего не выиграла — не должна фигурировать нигде.
    """
    customer_id = _insert_company(cur, "Заказчик Груп", "7700000001")
    company_a = _insert_company(cur, "Альфа Строй", "7700000002")
    company_b = _insert_company(cur, "Бета Сервис", "7700000003")
    company_c = _insert_company(cur, "Гамма Констракшн", "7700000004")
    _insert_company(cur, "Дельта Трейд", "7700000005")  # ничего не выигрывала

    tender_id = _insert_tender(cur, "Поставка оборудования", customer_id, 1_000_000)

    lot_1 = _insert_lot(cur, tender_id, "Лот 1: серверы", "IT", 100_000)
    lot_2 = _insert_lot(cur, tender_id, "Лот 2: лицензии", "IT", 200_000)
    lot_3 = _insert_lot(cur, tender_id, "Лот 3: стройматериалы", "Construction", 500_000)

    bid_a = _insert_bid(cur, lot_1, company_a, 90_000)
    bid_b = _insert_bid(cur, lot_2, company_b, 150_000)
    bid_c = _insert_bid(cur, lot_3, company_c, 500_000)

    today = dt.date.today()
    _insert_contractor(
        cur, lot_1, company_a, bid_a, "CTR-001", 90_000, today - dt.timedelta(days=10)
    )
    _insert_contractor(
        cur, lot_2, company_b, bid_b, "CTR-002", 150_000, today - dt.timedelta(days=5)
    )
    _insert_contractor(
        cur, lot_3, company_c, bid_c, "CTR-003", 500_000, today - dt.timedelta(days=40)
    )

    return {"a": company_a, "b": company_b, "c": company_c}


def test_top_companies_by_won_amount(conn):
    """
    Запрос top_companies_by_won_amount.sql:
    в окно последних 30 дней попадают только контракты компаний A и B,
    контракт C (40 дней назад) должен быть исключён.
    """
    with conn.cursor() as cur:
        ids = _seed_analytics_fixture(cur)
        query = (QUERIES_DIR / "top_companies_by_won_amount.sql").read_text()
        cur.execute(query)
        rows = cur.fetchall()

    companies_in_result = {row[0] for row in rows}
    assert ids["c"] not in companies_in_result, "контракт старше 30 дней не должен попадать в выборку"
    assert companies_in_result == {ids["a"], ids["b"]}

    # компания B выиграла на большую сумму (150 000 > 90 000) — должна быть первой
    assert rows[0][0] == ids["b"]
    assert rows[0][3] == 150_000
    assert rows[1][0] == ids["a"]
    assert rows[1][3] == 90_000


def test_avg_discount_by_category(conn):
    """
    Запрос avg_discount_by_category.sql:
    категория IT содержит 2 контракта (порог HAVING >= 2 пройден), Construction — только 1
    (компания C), поэтому Construction не должна попасть в результат.
    Средняя экономия по IT: лот 1 — 10%, лот 2 — 25%, среднее — 17.5%.
    """
    with conn.cursor() as cur:
        _seed_analytics_fixture(cur)
        query = (QUERIES_DIR / "avg_discount_by_category.sql").read_text()
        cur.execute(query)
        rows = cur.fetchall()

    categories = {row[0] for row in rows}
    assert categories == {"IT"}, "Construction должна быть отсечена HAVING count >= 2"

    category, count, avg_discount = rows[0]
    assert count == 2
    assert float(avg_discount) == pytest.approx(17.5, abs=0.01)
