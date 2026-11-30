"""Write batch results to PostgreSQL. Shared by the pandas runner and the Spark job."""
from __future__ import annotations

import pandas as pd
import json
from core.event_map import event_map

from storage import db


def publish(cars: pd.DataFrame, stats: pd.DataFrame, data_label: str, url: str | None = None, events=None, graph_scope=None) -> None:
    with db.connect(url) as conn:
        db.init_schema(conn)
        with conn.transaction():
            db.replace_table(conn, "car_results", cars)
            db.replace_table(conn, "item_stats", stats)
            graph = event_map(cars if events is None else events)
            graph['scope'] = graph_scope or 'Mapped analysis categories only'
            db.set_meta(conn, 'event_map', json.dumps(graph))
            db.set_meta(conn, "data_label", data_label)
            db.set_meta(conn, "refreshed_at", pd.Timestamp.now(tz="UTC").isoformat())
