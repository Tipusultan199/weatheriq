"""Protection against unsafe SQL and against numbers that no analysis produced. No database needed."""

from __future__ import annotations

import pytest

from weatheriq.assistant.guard import UnsafeQuery, check_sql, unverified_numbers

GOOD = [
    "SELECT family, sum(net_sales) FROM mart.sales_cube GROUP BY family",
    "WITH x AS (SELECT * FROM core.products) SELECT count(*) FROM x;",
    (
        "SELECT date_part('year', month), sum(units) FROM mart.sales_cube WHERE family = 'Seam Tapes' GROUP BY 1 ORDER"
        " BY 1"
    ),
    "SELECT extract(year FROM month) AS y FROM mart.sales_cube LIMIT 3",
    "SELECT product_name FROM core.products WHERE product_name ILIKE '%update%'",
    "SELECT a.sku_id FROM core.products a JOIN mart.price_actions b USING (sku_id)",
]
BAD = [
    "DELETE FROM core.customers",
    "DROP TABLE core.customers",
    "UPDATE core.products SET sku_code = 'x'",
    "INSERT INTO core.products VALUES (1)",
    "SELECT 1; DROP TABLE core.customers",
    "SELECT * FROM pg_catalog.pg_shadow",
    "SELECT * FROM pg_user",
    "SELECT pg_read_file('/etc/passwd')",
    "SELECT * FROM information_schema.tables",
    "SELECT * INTO core.copy FROM core.products",
    "COPY core.products TO '/tmp/x'",
    "WITH x AS (DELETE FROM core.products RETURNING *) SELECT * FROM x",
    "SELECT * FROM app.launch_tasks",
    "SELECT * FROM customers",
    "SELECT set_config('role', 'postgres', false)",
    "SELECT current_setting('data_directory')",
    "SELECT $$x$$",
    "SELECT E'\\x41'",
    "SELECT 1 -- comment",
    "SELECT /* x */ 1",
    "SELECT 'open",
    "SELECT dblink('host=x', 'SELECT 1')",
    "SELECT lo_import('/etc/passwd')",
    "EXPLAIN SELECT 1",
    "SET ROLE postgres",
    "",
    'SELECT "pg_sleep"(10)',
    "VACUUM",
    "CALL x()",
    "SELECT * FROM core.products FOR UPDATE",
]


@pytest.mark.parametrize("sql", GOOD)
def test_normal_queries_pass(sql):
    assert check_sql(sql) == sql.rstrip(";")


@pytest.mark.parametrize("sql", BAD)
def test_unsafe_queries_are_refused(sql):
    with pytest.raises(UnsafeQuery):
        check_sql(sql)


RESULT = [{
    "headline": "Gross profit fell by $4.63M (-5.5%)",
    "net_sales": 198_754_288.17,
    "margin": 0.3967,
    "units": 3_398_397,
}]


@pytest.mark.parametrize(
    "sentence",
    [
        "Net sales were $198.8M and the margin was 39.7%.",
        "Gross profit fell by $4.63M.",
        "Customers bought 3,398,397 units in 12 months of 2026.",
        "Net sales were about 199 million dollars.",
    ],
)
def test_numbers_from_the_results_are_accepted(sentence):
    assert unverified_numbers(sentence, RESULT) == []


@pytest.mark.parametrize(
    "sentence",
    ["Net sales were $201.4M.", "The margin was 41.2%.", "We lost 57 customers.", "Gross profit fell by $4.9M."],
)
def test_invented_numbers_are_found(sentence):
    assert unverified_numbers(sentence, RESULT)


def test_a_number_from_the_question_is_accepted():
    assert unverified_numbers("With 8% higher costs the margin falls.", RESULT, "What if costs rise by 8%?") == []
