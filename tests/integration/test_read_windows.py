"""Read windows must survive ClickHouse's HTTP parameter binding."""

import asyncio
from datetime import datetime, timedelta

import pytest

from db.clickhouse.client import ClickHouseClient
from rest.routers.internal import detectors
from rest.services import detector_reader, trace_discovery, trace_reader

from .conftest import T0, _insert, _span, _trace

pytestmark = pytest.mark.integration
PROJECT = "it_subsecond"
START = datetime.fromisoformat("2026-09-01T12:00:00.199999+02:00")
END = datetime(2026, 9, 1, 10, 0, 0, 400000)


@pytest.fixture(scope="module")
def samples(gateway):
    for ms in (199, 200, 399, 400):
        at = T0 + timedelta(milliseconds=ms)
        tid = str(ms)
        trace = _trace(PROJECT, tid, at, name=tid)
        span = _span(PROJECT, tid, tid, at, model=tid)
        _insert(gateway.admin, "traces", [trace])
        _insert(gateway.admin, "spans", [span])
        common = dict(project_id=PROJECT, trace_id=tid, timestamp=at, finding_id=tid)
        _insert(gateway.admin, "detector_runs", [dict(common, detector_id="d", run_id=tid)])
        _insert(gateway.admin, "detector_findings", [dict(common, summary=tid, payload="[]")])
    return ClickHouseClient(gateway.admin)


@pytest.fixture
def reader(samples, monkeypatch):
    monkeypatch.setattr(trace_reader, "get_clickhouse_client", lambda: samples)
    return trace_reader.TraceReaderService()


def test_trace_window(reader):
    page = reader.list_traces(PROJECT, start_after=START, end_before=END)
    assert page["meta"]["total"] == 2
    assert {row["trace_id"] for row in page["data"]} == {"200", "399"}
    matches = reader.matching_trace_ids(
        ["199", "200", "399", "400"],
        project_id=PROJECT,
        name=None,
        user_id=None,
        start_after=START,
        end_before=END,
        search_query=None,
        filters=[],
        include_evaluations=False,
    )
    assert set(matches) == {"200", "399"}


def test_session_window(reader):
    page = reader.list_sessions(PROJECT, start_after=START, end_before=END)
    assert [row["trace_count"] for row in page["data"]] == [2]
    assert reader.get_session(PROJECT, "session-1", START, END)["trace_count"] == 2


def test_user_window(reader):
    page = reader.list_users(PROJECT, start_after=START, end_before=END)
    assert [row["trace_count"] for row in page["data"]] == [2]


@pytest.mark.parametrize("module", [trace_reader, trace_discovery])
def test_suggestions(samples, monkeypatch, module):
    monkeypatch.setattr(module, "get_clickhouse_client", lambda: samples)
    reader = (
        module.TraceReaderService() if module is trace_reader else module.TraceDiscoveryService()
    )
    names = reader.get_distinct_trace_values(PROJECT, "name", START, END)
    assert {row["value"] for row in names} == {"200", "399"}
    models = reader.get_distinct_span_values(PROJECT, "model_name", START, END)
    assert {row["value"] for row in models} == {"200", "399"}
    # Adjacent windows within the same minute must not share the first answer.
    next_end = END + timedelta(milliseconds=1)
    names = reader.get_distinct_trace_values(PROJECT, "name", END, next_end)
    assert [row["value"] for row in names] == ["400"]
    models = reader.get_distinct_span_values(PROJECT, "model_name", END, next_end)
    assert [row["value"] for row in models] == ["400"]


def test_findings(samples, monkeypatch):
    monkeypatch.setattr(detector_reader, "get_clickhouse_client", lambda: samples)
    reader = detector_reader.DetectorReaderService()
    monkeypatch.setattr(reader, "_pg_rows", lambda sql, params: [])
    findings, total = reader.list_findings(PROJECT, 50, START, END, None, None)
    assert total == 2
    assert [row.trace_id for row in findings] == ["399", "200"]


def test_runs(samples, monkeypatch):
    monkeypatch.setattr(detectors, "get_clickhouse_client", lambda: samples)
    page = asyncio.run(detectors.list_detector_runs(PROJECT, "d", 0, 50, START, END, None, False))
    assert page["meta"]["total"] == 2
    assert [row["trace_id"] for row in page["data"]] == ["399", "200"]


def test_summary(samples, monkeypatch):
    monkeypatch.setattr(detectors, "get_clickhouse_client", lambda: samples)
    result = asyncio.run(detectors.list_detector_window_summary(PROJECT, START, END, False))
    assert result["data"]["d"]["run_count"] == 2


def test_counts(samples, monkeypatch):
    monkeypatch.setattr(detectors, "get_clickhouse_client", lambda: samples)
    result = detectors.list_trace_counts(PROJECT, START, END, "d", "day", "UTC")
    assert result["data"] == [{"bucket": "2026-09-01", "count": 2}]


def test_metadata_keys(samples, monkeypatch):
    monkeypatch.setattr(trace_discovery, "get_clickhouse_client", lambda: samples)
    keys = trace_discovery.TraceDiscoveryService().get_distinct_metadata_keys(PROJECT, START, END)
    assert {row["value"]: row["count"] for row in keys} == {"env": 2, "tier": 2}
