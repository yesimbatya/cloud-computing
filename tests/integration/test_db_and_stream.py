"""PostgreSQL round trip and the speed layer end to end (file source instead of Kafka)."""
import pandas as pd
import pytest

from core.pipeline import compute_cars
from core.stats import item_stats
from ingest.producer import DirSink, iter_messages, replay
from runners.publish import publish
from runners.spark_stream import handle_batch
from scripts.make_sample_data import make
from storage import db

pytestmark = pytest.mark.integration


@pytest.fixture
def published(db_url):
    filings, prices = make(n_filings=300)
    cars = compute_cars(filings, prices)
    publish(cars, item_stats(cars), "test data", db_url)
    with db.connect(db_url) as conn:
        with conn.cursor() as cur:
            cur.execute("TRUNCATE alerts")
        conn.commit()
    return filings, cars


def test_publish_round_trip(published, db_url):
    _, cars = published
    with db.connect(db_url) as conn:
        assert db.read_sql(conn, "SELECT count(*) AS n FROM car_results")["n"][0] == len(cars)
        assert db.get_meta(conn)["data_label"] == "test data"


def test_handle_batch_writes_one_alert_per_message(published, db_url):
    filings, _ = published
    msgs = pd.DataFrame(list(iter_messages(filings))[:25]).assign(sent_at=pd.Timestamp.now(tz="UTC").isoformat())
    with db.connect(db_url) as conn:
        load = lambda: db.read_sql(conn, "SELECT * FROM item_stats")
        write = lambda a: db.append_rows(conn, "alerts", a)
        assert handle_batch(msgs, load, write) == 25
        assert db.read_sql(conn, "SELECT count(*) AS n FROM alerts")["n"][0] == 25


def test_streaming_job_from_files(published, db_url, tmp_path):
    pytest.importorskip("pyspark")
    from runners.spark_stream import main as stream_main

    filings, _ = published
    sent = replay(iter_messages(filings), DirSink(tmp_path / "in", per_file=40), rate=0, limit=120)
    stream_main(["--source", "files", "--input", str(tmp_path / "in"),
                 "--checkpoint", str(tmp_path / "ckpt"), "--once", "--cores", "2"])
    with db.connect(db_url) as conn:
        alerts = db.read_sql(conn, "SELECT * FROM alerts")
    assert len(alerts) == sent
    assert (alerts["latency_ms"] >= 0).all()


def test_replay_and_retry_are_idempotent(published, db_url):
    from runners.spark_stream import _load_stats, _write_alerts
    filings, _ = published
    m = pd.DataFrame(list(iter_messages(filings))[:25]).assign(sent_at=pd.Timestamp.now(tz='UTC').isoformat())
    handle_batch(m, _load_stats, _write_alerts)
    handle_batch(m, _load_stats, _write_alerts)
    with db.connect(db_url) as conn:
        assert db.read_sql(conn, 'SELECT count(*) n FROM alerts').n[0] == 25


def test_failed_publish_keeps_previous_snapshot(published, db_url, monkeypatch):
    _, cars = published
    original = db.replace_table
    def fail(conn, table, frame):
        if table == 'item_stats':
            raise RuntimeError('injected failure')
        original(conn, table, frame.iloc[:1])
    monkeypatch.setattr(db, 'replace_table', fail)
    with pytest.raises(RuntimeError, match='injected'):
        publish(cars, item_stats(cars), 'broken', db_url)
    with db.connect(db_url) as conn:
        assert db.read_sql(conn, 'SELECT count(*) n FROM car_results').n[0] == len(cars)
        assert db.get_meta(conn)['data_label'] == 'test data'


def test_empty_replacement_commits(published, db_url):
    _, cars = published
    with db.connect(db_url) as conn:
        db.replace_table(conn, 'car_results', cars.iloc[:0])
    with db.connect(db_url) as conn:
        assert db.read_sql(conn, 'SELECT count(*) n FROM car_results').n[0] == 0


def test_dashboard_renders_with_live_alerts(published, db_url, monkeypatch):
    """The dashboard (app/adil_app.py) must render while the speed layer has written alerts."""
    from streamlit.testing.v1 import AppTest
    from pathlib import Path
    from runners.spark_stream import _load_stats, _write_alerts
    filings, _ = published
    msgs = pd.DataFrame(list(iter_messages(filings))[:3]).assign(sent_at=pd.Timestamp.now(tz='UTC').isoformat())
    handle_batch(msgs, _load_stats, _write_alerts)
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("ADIL_NO_BRIEFING", "1")
    for page in ['overview', 'portfolio', 'events']:
        at = AppTest.from_file(Path('app/adil_app.py').resolve(), default_timeout=120)
        at.query_params["r"] = page
        at.run()
        assert not at.exception, (page, at.exception)


def test_map_preserves_unanalysed_categories_without_expanding_cars(published, db_url):
    import json
    _, cars = published
    events = pd.DataFrame({'accession_no':['PUBLIC-A','PUBLIC-A','PUBLIC-A'],
                           'item_code':['2.02','2.03','9.01']})
    publish(cars, item_stats(cars), 'test data', db_url, events=events,
            graph_scope='All substantive items in selected filings')
    with db.connect(db_url) as conn:
        graph=json.loads(db.get_meta(conn)['event_map'])
        assert {n['id'] for n in graph['nodes']} == {'2.02','2.03'}
        assert graph['edges'] == [{'source':'2.02','target':'2.03','filings':1}]
        assert db.read_sql(conn,'SELECT count(*) n FROM car_results').n[0] == len(cars)
