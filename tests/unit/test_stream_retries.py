import pandas as pd
import psycopg
import pytest
from runners import spark_stream as s


def test_transient_db_failure_retries(monkeypatch):
    attempts = []
    class Connection:
        def __enter__(self): return self
        def __exit__(self, *args): return False
    monkeypatch.setattr(s.db, 'connect', lambda: Connection())
    monkeypatch.setattr(s.time, 'sleep', lambda _: None)
    def write(*args):
        attempts.append(1)
        if len(attempts) < 3: raise psycopg.OperationalError('unavailable')
    monkeypatch.setattr(s.db, 'append_rows', write)
    s._write_alerts(pd.DataFrame())
    assert len(attempts) == 3


def test_persistent_failure_propagates_for_checkpoint_recovery(monkeypatch):
    def fail(): raise psycopg.OperationalError('unavailable')
    monkeypatch.setattr(s.db, 'connect', fail)
    monkeypatch.setattr(s.time, 'sleep', lambda _: None)
    with pytest.raises(psycopg.OperationalError): s._write_alerts(pd.DataFrame())
