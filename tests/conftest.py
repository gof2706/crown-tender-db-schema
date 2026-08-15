import os
from pathlib import Path

import psycopg2
import pytest

DB_DSN = os.environ.get(
    "TEST_DATABASE_URL",
    "dbname=tender_db_schema user=testuser password=testpass host=localhost port=55432",
)

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "schema" / "001_init.sql"


@pytest.fixture()
def conn():
    connection = psycopg2.connect(DB_DSN)
    connection.autocommit = True
    with connection.cursor() as cur:
        # Полная переинициализация схемы перед каждым тестом — тесты независимы друг от друга.
        cur.execute(
            "DROP TABLE IF EXISTS contractors, bids, lots, tenders, companies CASCADE;"
        )
        cur.execute(SCHEMA_PATH.read_text())
    yield connection
    connection.close()
