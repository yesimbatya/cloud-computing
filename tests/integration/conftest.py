import os

import pytest


@pytest.fixture(scope="session")
def spark():
    pyspark = pytest.importorskip("pyspark")
    from runners.spark_batch import build_spark

    s = build_spark(cores=2, partitions=4)
    yield s
    s.stop()


@pytest.fixture(scope="session")
def db_url():
    import psycopg

    url = os.environ.get("DATABASE_URL", "postgresql://impact:impact@localhost:5432/impact")
    try:
        psycopg.connect(url, connect_timeout=2).close()
    except Exception:
        pytest.skip("PostgreSQL is not running (set DATABASE_URL or run `make up`)")
    os.environ["DATABASE_URL"] = url
    return url
