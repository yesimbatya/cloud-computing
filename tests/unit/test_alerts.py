import pandas as pd
import pytest

from core.alerts import ALERT_COLUMNS, build_alerts


def stats():
    return pd.DataFrame(
        [
            ("5.02", 5, 120, -0.004, 0.031, -1.2, False),
            ("5.02", 1, 120, -0.002, 0.020, -0.9, False),
        ],
        columns=["item_code", "window_days", "n", "mean_car", "mean_abs_car", "t_stat", "small_sample"],
    )


def messages():
    return pd.DataFrame(
        {
            "accession_no": ["A1", "A2"],
            "cik": ["0001", "0002"],
            "ticker": ["AAA", "BBB"],
            "item_code": ["5.02", "1.05"],
            "accepted_at": ["2024-07-02T21:00:00Z", "2024-07-02T21:01:00Z"],
            "sent_at": ["2024-07-02T21:00:00.000Z", "2024-07-02T21:00:00.000Z"],
        }
    )


NOW = pd.Timestamp("2024-07-02T21:00:00.250Z")


def test_alert_carries_the_one_week_history_for_its_item_code():
    a = build_alerts(messages(), stats(), processed_at=NOW).set_index("accession_no")
    assert a.loc["A1", "n"] == 120
    assert a.loc["A1", "mean_abs_car"] == pytest.approx(0.031)


def test_item_code_without_history_still_alerts():
    a = build_alerts(messages(), stats(), processed_at=NOW).set_index("accession_no")
    assert a.loc["A2", "n"] == 0
    assert bool(a.loc["A2", "small_sample"]) is True


def test_latency_is_measured_from_send_time():
    a = build_alerts(messages(), stats(), processed_at=NOW)
    assert a["latency_ms"].tolist() == pytest.approx([250.0, 250.0])


def test_columns():
    assert list(build_alerts(messages(), stats(), processed_at=NOW).columns) == ALERT_COLUMNS
