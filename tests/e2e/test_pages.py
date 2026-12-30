"""All 13 pages, light and dark, desktop and phone: complete, readable, nothing cut off, no errors."""

from __future__ import annotations

import re

import pytest

PAGES = {
    "/": "Executive Overview",
    "/sales": "Sales Analytics",
    "/products": "Product Portfolio",
    "/pricing": "Pricing Simulator",
    "/profitability": "Profitability Analysis",
    "/customers": "Customer and Distributor Analytics",
    "/market": "Market Intelligence",
    "/forecast": "Demand Forecasting",
    "/campaigns": "Marketing Campaigns",
    "/commercialization": "Product Commercialization",
    "/product-data": "Product Data Quality",
    "/assistant": "AI Business Assistant",
    "/reports": "Reports and Automation",
}
CHARTS = {
    "/": 2,
    "/sales": 3,
    "/products": 1,
    "/pricing": 1,
    "/profitability": 1,
    "/customers": 1,
    "/market": 1,
    "/forecast": 1,
    "/campaigns": 1,
    "/commercialization": 1,
}  # at least
BROKEN = re.compile(r"\b(NaN|undefined|null|Infinity|\[object)\b")

# Text with too little contrast to its background (WCAG AA: 4.5, large text 3). Colors with transparency are mixed first.
CONTRAST = """() => {
  const canvas = document.createElement('canvas').getContext('2d', { willReadFrequently: true })
  const rgba = (c) => { canvas.clearRect(0, 0, 1, 1); canvas.fillStyle = c; canvas.fillRect(0, 0, 1, 1); const d = canvas.getImageData(0, 0, 1, 1).data; return [d[0], d[1], d[2], d[3] / 255] }
  const mix = (a, b) => a.slice(0, 3).map((v, i) => v * a[3] + b[i] * (1 - a[3]))
  const light = (c) => { const [r, g, b] = c.map((v) => (v /= 255) <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4); return .2126 * r + .7152 * g + .0722 * b }
  const behind = (e) => { const all = []; for (; e; e = e.parentElement) { const c = rgba(getComputedStyle(e).backgroundColor); if (c[3] > 0) all.push(c); if (c[3] >= .999) break } let out = [255, 255, 255]; for (const c of all.reverse()) out = mix(c, out); return out }
  const bad = []
  for (const e of document.querySelectorAll('body *')) {
    if (e.closest('svg, [disabled], select, .sr-only') || ![...e.childNodes].some((n) => n.nodeType === 3 && n.data.trim()) || !e.getClientRects().length) continue
    const s = getComputedStyle(e), size = parseFloat(s.fontSize), need = size >= 24 || (size >= 18.66 && s.fontWeight >= 700) ? 3 : 4.5
    const back = behind(e), a = light(mix(rgba(s.color), back)), b = light(back), ratio = (Math.max(a, b) + .05) / (Math.min(a, b) + .05)
    if (ratio < need - .02) bad.push(`${ratio.toFixed(2)} "${e.innerText.trim().slice(0, 40)}" ${s.color} on ${back.map(Math.round)}`)
  }
  return [...new Set(bad)].slice(0, 12)
}"""

# Controls and pictures without a name for screen readers.
NAMELESS = """() => [...document.querySelectorAll('button, a[href], input, select, textarea, [role=img]')].filter((e) => e.getClientRects().length && !(
    e.getAttribute('aria-label') || e.title || e.innerText?.trim() && e.tagName !== 'SELECT' || e.labels?.length)).map((e) => e.outerHTML.slice(0, 160))"""

# Chart labels that leave their drawing.
CUT = """() => [...document.querySelectorAll('[data-chart]')].flatMap((c) => { const b = c.getBoundingClientRect(); return [...c.querySelectorAll('text')].filter((t) => {
    const r = t.getBoundingClientRect(); return r.width && (r.left < b.left - 1.5 || r.right > b.right + 1.5 || r.top < b.top - 1.5 || r.bottom > b.bottom + 1.5) }).map((t) => c.getAttribute('aria-label') + ': ' + t.textContent) })"""


@pytest.mark.parametrize("look", ["light", "dark", "phone"])
@pytest.mark.parametrize("path", PAGES)
def test_page(make, path, look):
    app = make("phone" if look == "phone" else "desktop", dark=look == "dark")
    page = app.open(path)
    assert page.title() == f"{PAGES[path]} | WeatherIQ"
    assert page.get_by_role("heading", level=1).inner_text() == PAGES[path]
    page.wait_for_timeout(400)  # charts finish drawing

    text = page.locator("body").inner_text()
    names = " ".join(
        page.locator("[aria-label]").evaluate_all("all => all.map((e) => e.getAttribute('aria-label'))")
    )  # what a screen reader says
    assert not BROKEN.search(text) and not BROKEN.search(names), BROKEN.search(text) or BROKEN.search(names)
    assert "ynthetic" in text, "each page says that the commercial data is synthetic"
    assert page.locator("[data-chart]").count() >= CHARTS.get(path, 0)
    drawn = page.locator("[data-chart]").evaluate_all(
        "all => all.map((c) => [c.getAttribute('aria-label'), c.querySelectorAll('svg path').length,"
        " c.querySelectorAll('svg text').length])"
    )
    assert all(paths > 3 and texts > 1 for _, paths, texts in drawn), drawn

    wide = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
    assert wide <= 0, f"the page is {wide} px wider than the screen"
    assert page.evaluate(CUT) == []
    assert page.evaluate(CONTRAST) == []
    assert page.evaluate(NAMELESS) == []
    assert page.evaluate("document.documentElement.dataset.theme") == ("dark" if look == "dark" else "light")


def test_menu_reaches_every_page(app):
    page = app.open("/")
    links = page.get_by_role("navigation", name="Pages").get_by_role("link")
    assert links.all_inner_texts() == list(PAGES.values())
    for i, (path, title) in enumerate(PAGES.items()):
        links.nth(i).click()
        app.arrive(title)
        assert page.evaluate("location.pathname") == path and page.evaluate("scrollY") == 0
        assert links.nth(i).get_attribute("aria-current") == "page"
    page.go_back()
    app.arrive(list(PAGES.values())[-2])


def test_unknown_address_leads_back(app):
    page = app.open("/no-such-page")
    assert page.get_by_role("heading", name="Page not found").is_visible()
    page.get_by_role("main").get_by_role("link").first.click()
    app.arrive("Executive Overview")


def test_theme_is_remembered(app):
    page = app.open("/")
    page.get_by_role("button", name="Switch to dark mode").click()
    assert page.evaluate("document.documentElement.dataset.theme") == "dark"
    page.reload()
    app.ready()
    assert page.evaluate("document.documentElement.dataset.theme") == "dark"
    page.get_by_role("button", name="Switch to light mode").click()
    assert page.evaluate("document.documentElement.dataset.theme") == "light"


def test_menu_on_a_phone(make):
    app = make("phone")
    page = app.open("/?period=quarter")
    page.get_by_role("button", name="Open menu").click()
    page.get_by_role("navigation", name="Pages").get_by_role("link", name="Demand Forecasting").click()
    app.arrive("Demand Forecasting")
    assert page.get_by_role("button", name="Close menu").count() == 0 and "period=quarter" in page.url


def test_keyboard_reaches_the_content(app):
    page = app.open("/")
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.innerText") == "Skip to content"
    page.keyboard.press("Enter")
    assert page.url.endswith("#main")
    page.keyboard.press("Tab")
    assert page.evaluate("document.querySelector('main').contains(document.activeElement)")
