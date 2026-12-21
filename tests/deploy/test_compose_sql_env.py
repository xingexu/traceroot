"""Self-hosted SQL gateway limits reach the REST process under Compose."""

import pytest

from shared.config import ClickHouseSettings


@pytest.mark.parametrize(
    "field",
    [
        "sql_max_execution_time",
        "sql_max_result_rows",
        "sql_max_result_bytes",
        "sql_max_memory_usage",
    ],
)
def test_rest_receives_sql_limit_with_code_default(compose_environment, field):
    name = f"CLICKHOUSE_{field.upper()}"
    default = ClickHouseSettings.model_fields[field].default
    assert compose_environment("rest")[name] == f"${{{name}:-{default}}}"
