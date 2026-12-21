"""Cost thresholds should compare to the stored decimal on both read paths."""

from datetime import timedelta
from decimal import Decimal

import pytest

from rest.schemas.dashboards import WidgetSpec
from rest.services.filters.translate import Predicate, build_conditions
from rest.services.widget_query import compile_widget_query

from .conftest import T0, _insert, _span, _trace

pytestmark = pytest.mark.integration
PROJECT = "cost-filters"


@pytest.fixture(scope="module")
def priced(gateway):
    row = _span(PROJECT, "s", "t", T0)
    row["cost"] = Decimal("0.000005")
    _insert(gateway.admin, "spans", [row])
    _insert(gateway.admin, "traces", [_trace(PROJECT, "t", T0)])
    return gateway.admin


@pytest.mark.parametrize("view", ["traces", "spans"])
@pytest.mark.parametrize(
    ("op", "trace_op", "threshold", "count"),
    [
        ("=", "eq", 0.000005, 1),
        (">", "gt", 0.000005, 0),
        ("<", "lt", 0.0000050001, 1),
        (">=", "gte", 0.0000050001, 0),
        ("=", "eq", 0.00000499999, 0),
    ],
)
def test_price_comparison(priced, view, op, trace_op, threshold, count):
    spec = WidgetSpec.model_validate(
        {
            "view": view,
            "filters": [{"field": "cost", "op": op, "value": threshold}],
            "metric": {"measure": "count", "agg": "count"},
            "display": {"type": "number"},
        }
    )
    sql, params = compile_widget_query(
        spec, PROJECT, T0 - timedelta(days=1), T0 + timedelta(days=1)
    )
    assert priced.query(sql, parameters=params).result_rows == [(count,)]

    params = {"project_id": PROJECT}
    condition = build_conditions([Predicate(field="cost", op=trace_op, value=threshold)], params)[0]
    sql = "SELECT count() FROM traces t WHERE project_id = {project_id:String} AND " + condition
    assert priced.query(sql, parameters=params).result_rows == [(count,)]
