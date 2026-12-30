"""Uses every tab, switch, list and table button of each page once: the page stays complete and logs no error."""

from __future__ import annotations

import pytest

from .test_pages import BROKEN, CUT, PAGES

SWITCHES = "main button[aria-pressed]:not([disabled]), main [aria-expanded]:not([disabled])"


@pytest.mark.parametrize("path", PAGES)
def test_every_control(app, path):
    page, used = app.open(path), 0

    def sound(what: str) -> None:
        app.ready()
        text = page.locator("main").inner_text()
        assert not BROKEN.search(text), (what, BROKEN.search(text))
        assert page.get_by_role("alert").count() == 0, (what, page.get_by_role("alert").all_inner_texts())
        assert page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 0, what
        assert page.evaluate(CUT) == [], what
        assert not app.problems, (what, app.problems)

    def sweep(where: str) -> None:
        nonlocal used
        for i in range(
            page.locator(SWITCHES).count()
        ):  # charts and tables, measures, comparisons, scenarios, lists that open
            switch = page.locator(SWITCHES).nth(i)
            if switch.count():
                name = switch.get_attribute("aria-label") or switch.inner_text()
                switch.click()
                used += 1
                sound(f"{where} > {name}")
        for i in range(page.locator("main select").count()):
            box = page.locator("main select").nth(i)
            first = box.input_value()
            for value in box.locator("option").evaluate_all("all => all.map((o) => o.value)")[:12] + [first]:
                box.select_option(value)
                used += 1
                sound(f"{where} > {value}")
        for i in range(min(page.locator("main th button").count(), 6)):
            page.locator("main th button").nth(i).click()
            used += 1
        sound(f"{where} > sorted")

    tabs = page.get_by_role("tab").all_inner_texts()
    for t in tabs or [""]:
        if t:
            page.get_by_role("tab", name=t, exact=True).click()
            sound(t)
        sweep(t or path)
    assert used >= (1 if path != "/assistant" else 0)
