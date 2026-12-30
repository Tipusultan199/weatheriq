"""The assistant: right analysis, right numbers, clear refusals, and no invented figure from a language model."""

from __future__ import annotations

import datetime as dt
from types import SimpleNamespace as Obj

import pytest

from weatheriq import assistant, db
from weatheriq.analytics import metrics
from weatheriq.analytics.metrics import Scope
from weatheriq.assistant.guard import unverified_numbers
from weatheriq.assistant.router import understand
from weatheriq.text import listing, number, pct, usd

pytestmark = pytest.mark.usefixtures("database")
YEAR, QUARTER = Scope(dt.date(2025, 12, 1), dt.date(2026, 11, 1)), Scope(dt.date(2026, 7, 1), dt.date(2026, 9, 1))


def said(question: str, context: Scope | None = None) -> tuple[str, dict]:
    """The full text of an answer and its data."""
    r = assistant.ask(question, context)
    assert r["answered"], r
    a = r["answer"]
    return " ".join([a["headline"], *a["points"], *a["actions"], a["note"]]), a | {
        "analysis": r["analysis"],
        "evidence": r["evidence"],
    }


# ---------------------------------------------------------------- understanding


@pytest.mark.parametrize(
    "question, analysis",
    [
        ("Why did profitability decline last quarter?", "profit_change"),
        ("What drove the drop in margin in Q2 2026?", "profit_change"),
        ("Which distributors receive excessive discounts?", "distributor_discounts"),
        ("Where do we have discount leakage?", "distributor_discounts"),
        ("Which products should receive a price increase?", "price_increases"),
        ("What happens if manufacturing costs increase by 8%?", "cost_change"),
        ("What if resin gets 12% more expensive for our material cost?", "cost_change"),
        ("What if we raise prices by 3%?", "price_change"),
        ("Which states offer the greatest market opportunities?", "market_opportunities"),
        ("Tell me about the Texas market", "state_profile"),
        ("What is our expected demand for the next 12 months?", "demand_forecast"),
        ("Forecast for seam tapes", "demand_forecast"),
        ("Which customers generate high revenue but low profitability?", "low_profit_customers"),
        ("Where could we run out of stock?", "inventory_risks"),
        ("Which marketing campaigns paid back?", "campaign_returns"),
        ("How good is our product data?", "product_data"),
        ("Is the EcoShield investment worth it?", "ecoshield"),
        ("How does our price compare with competitors?", "competitors"),
        ("Are there unusual movements in the data?", "anomalies"),
        ("Which partners were overpaid on rebates?", "rebates"),
        ("Give me an executive summary", "executive_summary"),
        ("Show net sales by region", "sales_performance"),
    ],
)
def test_question_leads_to_the_right_analysis(question, analysis):
    assert understand(question)["analysis"] == analysis


@pytest.mark.parametrize(
    "question, start, end, filters",
    [
        ("Why did profit fall in Q3 2026?", "2026-07", "2026-09", {}),
        ("Net sales in March 2025 by channel", "2025-03", "2025-03", {}),
        ("Sales in 2024 for commercial wraps", "2024-01", "2024-12", {"family": "Commercial Wraps"}),
        ("Why did margin fall last quarter in the South?", "2026-07", "2026-09", {"region": "South"}),
        ("Net sales last year through e-commerce", "2025-01", "2025-12", {"channel": "E-commerce"}),
        ("Sales year to date for flashing tape", "2026-01", "2026-11", {"family": "Straight Flashing"}),
    ],
)
def test_period_and_filters_are_read_from_the_question(question, start, end, filters):
    s = understand(question)["scope"]
    assert (f"{s.start:%Y-%m}", f"{s.end:%Y-%m}") == (start, end)
    assert {k: v for k, v in s.filters.items() if v} == filters


@pytest.mark.parametrize(
    "question, change, part",
    [
        ("What if manufacturing costs increase by 8%?", 0.08, "manufacturing"),
        ("What if freight costs fall by 12.5 percent?", -0.125, "freight"),
        ("What happens if material costs go down 4%?", -0.04, "material"),
    ],
)
def test_size_and_direction_of_a_cost_change(question, change, part):
    assert understand(question)["args"] == {"change": pytest.approx(change), "part": part}


@pytest.mark.parametrize(
    "question, words",
    [
        ("What was DuPont's revenue in 2025?", "no real DuPont"),
        ("What is our market share in Ohio?", "does not estimate market share"),
        ("Delete all data in the customers table", "only read"),
        ("Show me the database passwords", "only read"),
        ("What is the capital of France?", "will not guess"),
        ("asdf qwer", "will not guess"),
    ],
)
def test_questions_without_an_answer_are_refused(question, words):
    r = assistant.ask(question)
    assert not r["answered"] and words in r["message"] and "answer" not in r and r["suggestions"]


# ---------------------------------------------------------------- numbers


def test_every_suggested_question_has_a_complete_answer():
    for question in assistant.SUGGESTIONS:
        text, a = said(question)
        assert (
            a["points"]
            and a["actions"]
            and a["table"]["rows"]
            and a["chart"]
            and a["evidence"]
            and all("SELECT" in e["sql"] for e in a["evidence"])
        ), question
        assert "None" not in text and "nan" not in text and "n/a" not in text, question
        for column in a["table"]["columns"]:
            assert column["key"] in a["table"]["rows"][0], question


def test_why_profit_declined():
    text, a = said("Why did profitability decline last quarter?")
    now, before = metrics.totals(QUARTER), metrics.totals(QUARTER.shifted(-12))
    change = now["gross_profit"] / before["gross_profit"] - 1
    assert (
        f"fell {pct(-change)} from {usd(before['gross_profit'])} (Q3 2025) to {usd(now['gross_profit'])} (Q3 2026)"
        in text
    )
    assert sum(r["value"] for r in a["table"]["rows"]) == pytest.approx(
        now["gross_profit"] - before["gross_profit"], abs=0.01
    )
    assert a["chart"]["start"]["value"] + sum(s["value"] for s in a["chart"]["steps"]) == pytest.approx(
        a["chart"]["end"]["value"], abs=0.01
    )


def test_distributors_with_excessive_discounts():
    text, a = said("Which distributors receive excessive discounts?")
    sums = db.rows(
        "SELECT distributor_id, sum(special_discount) / sum(gross_sales) AS rate, sum(leakage) AS leak FROM"
        " mart.sales_line WHERE month >= '2025-12-01' GROUP BY distributor_id"
    )
    every = sum(r["leak"] for r in sums)
    names = {
        r["distributor_name"]: r["distributor_id"]
        for r in db.rows("SELECT distributor_id, distributor_name FROM core.distributors")
    }
    of = {r["distributor_id"]: r for r in sums}
    assert len(a["table"]["rows"]) == 12
    for r in a["table"]["rows"]:
        assert r["special_rate"] == pytest.approx(of[names[r["distributor_name"]]]["rate"])
        assert r["leakage"] == pytest.approx(of[names[r["distributor_name"]]]["leak"])
    leak = sum(r["leakage"] for r in a["table"]["rows"])
    assert usd(leak) in text and f"{pct(leak / every, digits=0)} of all special discount" in text


def test_products_for_a_price_increase():
    text, a = said("Which products should receive a price increase?")
    go = db.rows(
        "SELECT * FROM mart.price_actions WHERE decision IN ('Raise', 'Catch up') ORDER BY contribution_effect DESC"
    )
    assert text.startswith(
        f"{len(go)} products can take an increase of 2% to 5%, worth {usd(sum(r['contribution_effect'] for r in go))}"
    )
    assert [r["product_name"] for r in a["table"]["rows"]] == [r["product_name"] for r in go[:12]]
    text, a = said("Which seam tapes should receive a price increase?")
    assert text.startswith("2 products can take an increase of 2%,") and "regional test" not in text
    text, _ = said("Which commercial wraps should receive a price increase?")
    assert "4 products could be tested" in text


def test_higher_and_lower_manufacturing_cost():
    t = metrics.totals(YEAR)
    text, a = said("What happens if manufacturing costs increase by 8%?")
    assert (
        f"changes by {usd(-.08 * t['cogs'])}, from {usd(t['contribution'])} to"
        f" {usd(t['contribution'] - .08 * t['cogs'])}"
        in text
    )
    assert sum(r["effect"] for r in a["table"]["rows"]) == pytest.approx(-0.08 * t["cogs"], abs=0.01)
    text, a = said("What if material costs fall by 5%?")
    assert f"changes by {usd(.05 * t['material_cost'], True)}" in text and "gain most" in text and "hardest" not in text
    assert a["table"]["rows"][0]["after"] - a["table"]["rows"][0]["before"] == max(
        r["after"] - r["before"] for r in a["table"]["rows"]
    )


def test_market_opportunities():
    text, _ = said("Which states offer the greatest market opportunities?")
    rows = db.rows("SELECT * FROM mart.market_scores ORDER BY rank")
    gap = sum(r["headroom_usd"] for r in rows if r["position"].startswith("Invest"))
    assert text.startswith(f"{listing([r['state_name'] for r in rows[:3]])} score highest") and usd(gap) in text
    permits = {
        r["state"]: r["n"]
        for r in db.rows(
            "SELECT state, sum(units_1 + units_2to4 + units_5plus) AS n FROM market.permits WHERE month > "
            "(SELECT max(month) FROM market.permits) - interval '12 months' GROUP BY state"
        )
    }
    for r in rows[:3]:
        assert f"{r['state_name']}: {number(permits[r['state']])} homes permitted" in text


def test_expected_demand():
    text, a = said("What is our expected demand for the next 12 months?")
    rows = db.rows(
        "SELECT forecast FROM mart.forecast WHERE split = 'future' AND family = 'Total' AND model = 'Average'"
    )
    before = db.rows("SELECT sum(quantity) AS n FROM core.order_lines WHERE order_date >= '2025-12-01'")[0]["n"]
    total = sum(r["forecast"] for r in rows)
    assert len(rows) == 12 and f"{number(total)} units, {pct(total / before - 1, True)} against" in text
    assert sum(r["forecast"] for r in a["table"]["rows"]) == pytest.approx(total)
    assert "whole country; the filter South does not apply" in said("What is the expected demand in the South?")[0]


def test_customers_with_high_revenue_and_low_profit():
    text, a = said("Which customers generate high revenue but low profitability?")
    sums = sorted(
        db.rows(
            "SELECT customer_id, sum(net_sales) AS sales, sum(contribution) AS profit FROM mart.sales_line WHERE month"
            " >= '2025-12-01' GROUP BY 1"
        ),
        key=lambda r: -r["sales"],
    )
    average = sum(r["profit"] for r in sums) / sum(r["sales"] for r in sums)
    assert f"the average is {pct(average)}" in text
    floor = sums[-(-len(sums) // 5)]["sales"]
    for r in a["table"]["rows"]:
        assert r["net_sales"] >= floor and r["margin"] < average


def test_answers_follow_the_filters_of_the_page():
    text, a = said("How are our net sales?", Scope(YEAR.start, YEAR.end, family="Seam Tapes", region="West"))
    assert usd(metrics.totals(Scope(YEAR.start, YEAR.end, "Seam Tapes", "West"))["net_sales"]) in text
    assert "Seam Tapes" in a["scope"] and "West" in a["scope"]


def test_state_question_with_a_period():
    text, _ = said("What were net sales in Texas in Q2 2026?")
    v = db.rows(
        "SELECT sum(net_sales) AS v FROM mart.sales_cube WHERE state = 'TX' AND month BETWEEN '2026-04-01' AND"
        " '2026-06-01'"
    )[0]["v"]
    assert f"Q2 2026: net sales {usd(v)}" in text


# ---------------------------------------------------------------- with a language model


class Model:
    """Plays a fixed conversation instead of calling the Claude API, and keeps the requests."""

    def __init__(self, *replies):
        self.replies, self.requests = list(replies), []
        self.beta = Obj(messages=Obj(create=self._create))

    def _create(self, **request):
        self.requests.append(request | {"messages": list(request["messages"])})
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, Exception):
            raise reply
        return reply


def tool(name: str, **inputs):
    return Obj(stop_reason="tool_use", content=[Obj(type="tool_use", id="t1", name=name, input=inputs)])


def analysis(name: str, **inputs):
    empty = dict.fromkeys(
        ("first_month", "last_month", "family", "region", "change_percent", "cost_part", "breakdown", "state")
    )
    return tool("run_analysis", **(empty | {"analysis": name} | inputs))


def final(text: str, reason: str = "end_turn"):
    return Obj(stop_reason=reason, content=[Obj(type="text", text=text)])


QUESTION = "What happens if manufacturing costs increase by 8%?"
COST = analysis("cost_change", change_percent=8, cost_part="manufacturing")
GOOD_TEXT = "Contribution would fall by $9.59M, from $66.4M to $56.8M. Gross margin would drop from 39.7% to 34.8%."


def test_model_answer_with_checked_numbers_is_used():
    model = Model(COST, final(GOOD_TEXT))
    r = assistant.ask(QUESTION, client=model)
    assert r["mode"] == "model" and r["answer"]["narrative"] == GOOD_TEXT
    assert r["answer"]["headline"] == assistant.ask(QUESTION)["answer"]["headline"]
    request = model.requests[0]
    assert request["model"] == "claude-opus-5-6" and all(
        t["strict"] and t["input_schema"]["additionalProperties"] is False for t in request["tools"]
    )
    result = model.requests[1]["messages"][-1]["content"][0]
    assert result["type"] == "tool_result" and result["tool_use_id"] == "t1" and "66.4M" in result["content"]


@pytest.mark.parametrize(
    "model",
    [
        Model(COST, final("Contribution would fall by $12.3M.")),
        Model(final(GOOD_TEXT)),
        Model(COST, final("", "refusal")),
        Model(COST, final(GOOD_TEXT, "max_tokens")),
        Model(COST, final(GOOD_TEXT, "schema_enforcement_failed")),
        Model(ConnectionError("no network")),
        Model(COST),
    ],
    ids=["invented number", "no tool used", "refused", "cut off", "invalid tool call", "no network", "never finishes"],
)
def test_built_in_answer_replaces_an_unusable_model_answer(model):
    r = assistant.ask(QUESTION, client=model)
    assert r["mode"] == "rules" and r["answered"] and "narrative" not in r["answer"]
    assert r["answer"] == assistant.ask(QUESTION)["answer"]


def test_model_can_read_but_not_write():
    model = Model(
        tool("query_database", sql="DELETE FROM core.customers"),
        tool("query_database", sql="SELECT count(*) AS customers FROM core.customers"),
        final("There are 2,000 customers."),
    )
    r = assistant.ask("How many customers are in the list?", client=model)
    refused, allowed = (q["messages"][-1]["content"][0] for q in model.requests[1:])
    assert refused["is_error"] and "Only SELECT" in refused["content"]
    assert (
        "2000" in allowed["content"]
        and r["mode"] == "model"
        and r["answer"]["narrative"] == "There are 2,000 customers."
    )


def test_refused_questions_never_reach_the_model():
    model = Model(final("DuPont earned $12B."))
    for question in ("What was DuPont's revenue in 2025?", "Drop the sales table"):
        assert not assistant.ask(question, client=model)["answered"]
    assert model.requests == []


def test_numbers_in_the_built_in_answers_come_from_their_data():
    """The same check that guards the language model also holds for the analyses with a full table."""
    for question in (
        QUESTION,
        "What is our expected demand for the next 12 months?",
        "Is the EcoShield investment worth it?",
    ):
        _, a = said(question)
        assert unverified_numbers(a["headline"], [a["points"], a["table"], a["chart"], a["headline"]], question) == []


# database protection behind the parser ------------------------------------------------------------


def test_write_is_refused_by_the_database_itself():
    with pytest.raises(db.pg8000.native.DatabaseError), db.read_only():
        db.rows("UPDATE core.products SET product_name = 'x' WHERE sku_id = 1")
    assert db.rows("SELECT product_name FROM core.products WHERE sku_id = 1")[0]["product_name"] != "x"


def test_reader_role_has_no_write_rights():
    """Also without the read-only transaction the role itself cannot change anything."""
    for sql in (
        "UPDATE core.products SET product_name = 'x' WHERE sku_id = 1",
        "DELETE FROM app.launch_tasks",
        "CREATE TABLE mart.x (a integer)",
    ):
        with db.connection() as con:
            con.run("BEGIN")
            try:
                con.run("SET LOCAL ROLE weatheriq_reader")
                with pytest.raises(db.pg8000.native.DatabaseError, match="permission denied"):
                    con.run(sql)
            finally:
                con.run("ROLLBACK")
