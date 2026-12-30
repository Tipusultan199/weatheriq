"""Understands a question without a language model: which analysis, which period, which filters."""

from __future__ import annotations

import datetime as dt
import re

from ..analytics.metrics import Scope, add_months, calendar
from ..geo import STATES

INTENTS: list[tuple[str, list[tuple[str, int]]]] = [  # (analysis, [(pattern, points)])
    (
        "profit_change",
        [
            (r"\bwhy\b.*\b(profit|margin|gp)\w*", 6),
            (
                r"\b(profit|margin)\w*\b.*\b(declin|drop|fall|fell|decreas|down|lower|chang|increas|rise|rose|improv)\w*",
                5,
            ),
            (r"\b(declin|drop|fall|fell|decreas|chang|increas|rise|improv|drove|driv)\w*\b.*\b(profit|margin)\w*", 5),
            (r"\b(bridge|price.volume.mix|pvm|drivers?)\b", 4),
            (r"\bprofitab\w*", 1),
        ],
    ),
    (
        "distributor_discounts",
        [
            (r"\bdistributors?\b.*\b(discount|leak|special)\w*", 7),
            (r"\b(discount|leak)\w*\b.*\bdistributors?\b", 7),
            (r"\bdiscount leak\w*", 6),
            (r"\b(excessive|unapproved)\b.*\bdiscount\w*", 5),
            (r"\bdiscount\w*", 2),
        ],
    ),
    (
        "price_increases",
        [
            (r"\b(which|what)\b.*\b(products?|skus?|items?)\b.*\b(price (increase|rise)|raise|increase)\w*", 8),
            (r"\b(raise|increase)\b.*\bprices?\b", 4),
            (r"\bunderpriced\b", 6),
            (r"\bprice (increase|recommendation)s?\b", 4),
            (r"\belasticit\w*", 4),
        ],
    ),
    (
        "cost_change",
        [
            (r"\b(what|how)\b.*\b(cost|resin|material|freight)\w*\b.*\d+(\.\d+)?\s*(%|percent)", 9),
            (r"\bcosts?\b.*\b(increase|rise|go up|decrease|fall|drop)\w*", 4),
            (r"\bcost sensitivity\b", 5),
        ],
    ),
    (
        "price_change",
        [
            (r"\bprices?\b.*\b(by|of)?\s*\d+(\.\d+)?\s*(%|percent)", 7),
            (r"\d+(\.\d+)?\s*(%|percent)\s+(price|pricing)", 7),
        ],
    ),
    (
        "market_opportunities",
        [
            (r"\b(states?|markets?|regions?)\b.*\b(opportunit|potential|attractive|expand|grow|invest)\w*", 7),
            (r"\b(opportunit|expand|invest)\w*\b.*\b(states?|markets?|regions?)\b", 7),
            (r"\bmarket opportunit\w*", 6),
            (r"\bdistribution gaps?\b", 6),
            (r"\b(building )?permits?\b", 4),
        ],
    ),
    (
        "demand_forecast",
        [
            (r"\b(forecast|predict|projection|outlook)\w*", 6),
            (r"\bexpected demand\b", 8),
            (r"\bdemand\b.*\b(next|coming|future)\b", 7),
            (r"\bnext (12|twelve) months\b", 4),
            (r"\bdemand\b", 2),
        ],
    ),
    (
        "low_profit_customers",
        [
            (r"\bcustomers?\b.*\b(low|unprofitab|poor|least|bad|cost.to.serve)\w*", 7),
            (r"\b(low|poor|unprofitab)\w*\b.*\b(profit|margin)\w*\b.*\bcustomers?\b", 7),
            (r"\bcustomers?\b.*\bprofit\w*", 5),
            (r"\bcustomers?\b", 2),
        ],
    ),
    ("inventory_risks", [(r"\b(inventory|stock|stock.?outs?|overstock\w*|days of supply|reorder)\b", 7)]),
    (
        "campaign_returns",
        [
            (r"\b(campaigns?|marketing (roi|spend|return))\b", 7),
            (r"\b(roi|return on)\b.*\bmarketing\b", 7),
            (r"\btrade shows?\b", 5),
        ],
    ),
    ("product_data", [(r"\b(product data|data quality|listings?|duplicate skus?|specifications?)\b", 6)]),
    ("ecoshield", [(r"\becoshield\b", 10), (r"\b(new product|business case|npv|irr|payback|launch)\b", 6)]),
    (
        "competitors",
        [
            (r"\bcompetit\w*", 7),
            (r"\b(henry|blueskin|zip system|barricade|certainteed|certawrap|obdyke|hydrogap)\b", 7),
            (r"\bprice per square foot\b", 6),
        ],
    ),
    (
        "anomalies",
        [(r"\b(anomal|unusual|outlier|strange|abnormal)\w*", 8), (r"\breturns?\b.*\b(jump|spike|rise|increase)\w*", 6)],
    ),
    ("rebates", [(r"\brebates?\b", 8), (r"\boverpaid\b", 5)]),
    (
        "executive_summary",
        [
            (r"\b(executive|monthly|management)\b.*\b(summary|report|overview|brief)\b", 8),
            (r"\b(summar\w+|overview|how are we doing|how is the business)\b", 5),
        ],
    ),
    (
        "sales_performance",
        [
            (r"\b(revenue|net sales|sales|turnover)\b", 4),
            (r"\b(best|top|worst)\b.*\b(products?|skus?|famil\w+|states?|regions?|channels?)\b", 5),
            (r"\bbudget\b", 4),
            (r"\bgrowth\b", 2),
        ],
    ),
]
FAMILIES = [
    ("Commercial Wraps", r"commercial ?wraps?"),
    (
        "Residential Wraps",
        r"home ?wraps?|house ?wraps?|drain ?wraps?|stucco ?wraps?|therma ?wraps?|weathermate plus|residential wraps?",
    ),
    ("Flexible Flashing", r"flex ?wraps?|flexible( flashings?)?"),
    ("Seam Tapes", r"seam tapes?|tyvek tapes?|construction tapes?|\btapes\b"),
    ("Straight Flashing", r"straight ?flash\w*|flashings?|multitemp|duragard"),
    ("Roofing Underlayments", r"roof\w*|protec\b|underlayments?"),
    ("Fluid-Applied & Accessories", r"fluid.applied|fluid|liquid ?armor|sealants?|accessor\w+"),
]
CHANNELS = [
    ("Pro Dealer", r"pro dealers?|dealers?|lumber ?yards?"),
    ("Wholesale Distributor", r"wholesal\w*"),
    ("Home Center", r"home centers?|retail\b|big box"),
    ("Direct Builder", r"direct builders?|direct channel|builders?"),
    ("E-commerce", r"e-?commerce|online"),
]
MONTHS = "january february march april may june july august september october november december".split()
DOWN = r"\b(decreas|fall|fell|drop|declin|lower|reduc|cut|down|cheaper|go down)\w*"
WRITE = r"\b(delete|drop|truncate|alter|insert|grant)\b.*\b(table|data|database|rows?|records?|everything|all)\b|;\s*\w+|\bpasswords?\b"
REAL_COMPANY = (
    r"\bdupont('s)?\b.*\b(revenue|sales|profit|earnings|market share|stock price|share"
    r" price|employees|margin|ebitda)\b|\b(market share)\b|\b(stock|share) price\b"
)


def find_period(q: str) -> Scope | None:
    c = calendar()
    last, quarter = c["last"], c["quarter"]
    if m := re.search(r"\bq([1-4])\s*(?:of\s*)?(20\d\d)\b", q):
        start = dt.date(int(m[2]), 3 * int(m[1]) - 2, 1)
        return Scope(start, add_months(start, 2))
    if re.search(r"\b(last|previous|past|latest) quarter\b", q):
        return quarter
    if re.search(r"\bthis quarter\b", q):
        return Scope(dt.date(last.year, (last.month - 1) // 3 * 3 + 1, 1), last)
    if re.search(r"\b(last|latest|past) month\b", q):
        return Scope(last, last)
    if m := re.search(rf"\b({'|'.join(MONTHS)})\s+(20\d\d)\b", q):
        d = dt.date(int(m[2]), MONTHS.index(m[1]) + 1, 1)
        return Scope(d, d)
    if re.search(r"\b(last|past) (12|twelve) months\b", q):
        return c["periods"][0]["scope"]
    if re.search(r"\b(this year|year to date|ytd)\b", q):
        return Scope(dt.date(last.year, 1, 1), last)
    if re.search(r"\b(last|previous) year\b", q):
        return Scope(dt.date(last.year - 1, 1, 1), dt.date(last.year - 1, 12, 1))
    if m := re.search(r"\b(202\d)\b", q):
        year = int(m[1])
        return Scope(dt.date(year, 1, 1), min(dt.date(year, 12, 1), last))
    return None


def understand(question: str, context: Scope | None = None) -> dict:
    """Returns the analysis name and its inputs, or a reason why the question cannot be answered."""
    q = " " + re.sub(r"\s+", " ", question.lower()).strip() + " "
    if re.search(WRITE, q):
        return {"analysis": None, "reason": "read_only"}
    if re.search(REAL_COMPANY, q):
        return {"analysis": None, "reason": "real_company"}
    scores = {name: sum(p for pattern, p in patterns if re.search(pattern, q)) for name, patterns in INTENTS}
    state = next(
        (
            s
            for s in sorted(STATES, key=lambda s: -len(s["state_name"]))
            if re.search(rf"\b{s['state_name'].lower()}\b", q)
        ),
        None,
    )
    rest = q.replace(state["state_name"].lower(), " ") if state else q
    if state:
        scores["state_profile"] = 5 + scores["market_opportunities"]
    name = max(scores, key=lambda n: scores[n])
    if scores[name] < 4:
        return {"analysis": None, "reason": "unknown"}
    percent = re.search(r"(\d+(?:\.\d+)?)\s*(?:%|percent)", q)
    change = float(percent[1]) / 100 * (-1 if re.search(DOWN, q) else 1) if percent else None
    family = next((f for f, pattern in FAMILIES if re.search(rf"\b(?:{pattern})", rest)), None)
    region = next(
        (r for r in ("Northeast", "Midwest", "South", "West") if re.search(rf"\b(?:the |in )?{r.lower()}\b", rest)),
        None,
    )
    channel = (
        next((c for c, pattern in CHANNELS if re.search(rf"\b(?:{pattern})\b", rest)), None)
        if name in ("sales_performance", "profit_change")
        else None
    )
    found = find_period(q)
    base = found or context or calendar()["periods"][0]["scope"]
    if name == "profit_change" and not found and not context:
        base = calendar()["quarter"]
    scope = Scope(
        base.start,
        base.end,
        family or (context.family if context else None),
        region or (context.region if context else None),
        channel or (context.channel if context else None),
    )
    args: dict = {}
    if name == "cost_change":
        args = {
            "change": change if change is not None else 0.05,
            "part": (
                "freight"
                if "freight" in q or "transport" in q
                else "material" if re.search(r"\b(resin|material|raw)\b", q) else "manufacturing"
            ),
        }
    elif name == "price_change":
        args = {"change": change if change is not None else 0.03}
    elif name == "sales_performance":
        args = {
            "by": next(
                (
                    b
                    for b, p in (
                        ("sku", r"\b(skus?|products?)\b"),
                        ("state", r"\bstates?\b"),
                        ("region", r"\bregions?\b"),
                        ("channel", r"\bchannels?\b"),
                    )
                    if re.search(p, q)
                ),
                "family",
            )
        }
    elif name == "profit_change" and re.search(r"\b(previous|prior) quarter\b|\bquarter before\b", q):
        args = {"compare": "previous"}
    elif name == "state_profile":
        args = {"state": state["state"]}
    return {"analysis": name, "scope": scope, "args": args, "score": scores[name]}
