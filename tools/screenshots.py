"""Takes the pictures in docs/screenshots from a running application.

python -m weatheriq serve
python tools/screenshots.py [http://127.0.0.1:8000]
"""

from __future__ import annotations

import sys
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

TARGET = Path(__file__).resolve().parents[1] / "docs" / "screenshots"
DESKTOP, PHONE = {"width": 1440, "height": 900}, {"width": 390, "height": 844}
READY = "!document.querySelector('[role=status]:not(p)') && !document.querySelector('[aria-busy=true]')"


def tab(name: str):
    return lambda page: page.get_by_role("tab", name=name).click()


def plan(page: Page) -> None:
    """Recommended prices while material gets 4% more expensive."""
    page.get_by_role("button", name="Use the recommended prices").click()
    page.get_by_role("slider", name="Material cost", exact=True).fill("0.04")


def ask(page: Page) -> None:
    page.get_by_role("button", name="Why did profitability decline last quarter?").click()
    page.locator("[data-answer]").first.wait_for()


SHOTS = [  # file, address, steps before the picture, dark mode, screen
    ("01-executive-overview", "/", None, False, DESKTOP),
    ("02-sales-analytics", "/sales", None, False, DESKTOP),
    ("03-product-portfolio", "/products", None, False, DESKTOP),
    ("04-pricing-simulator", "/pricing", plan, False, DESKTOP),
    ("05-profitability-analysis", "/profitability", None, False, DESKTOP),
    ("06-customers", "/customers", None, False, DESKTOP),
    ("07-market-intelligence", "/market", None, False, DESKTOP),
    ("08-demand-forecasting", "/forecast", None, False, DESKTOP),
    ("09-marketing-campaigns", "/campaigns", None, False, DESKTOP),
    ("10-business-case", "/commercialization", None, False, DESKTOP),
    ("11-launch-tracker", "/commercialization", tab("Launch tracker"), False, DESKTOP),
    ("12-product-data-quality", "/product-data", None, False, DESKTOP),
    ("13-assistant", "/assistant", ask, False, DESKTOP),
    ("14-reports", "/reports", None, False, DESKTOP),
    ("15-dark-mode", "/profitability", None, True, DESKTOP),
    ("16-phone", "/", None, False, PHONE),
]


def main(url: str) -> None:
    TARGET.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for name, path, steps, dark, size in SHOTS:
            scale = 2 if size is PHONE else 1
            context = browser.new_context(viewport=size, reduced_motion="reduce", device_scale_factor=scale)
            if dark:
                context.add_init_script("localStorage.setItem('theme', 'dark')")
            page = context.new_page()
            page.goto(url + path)
            page.wait_for_load_state("networkidle")
            page.wait_for_function(READY)
            if steps:
                steps(page)
                page.wait_for_load_state("networkidle")
                page.wait_for_function(READY)
            page.wait_for_timeout(700)  # charts finish drawing
            page.screenshot(path=TARGET / f"{name}.png")
            context.close()
            print(name)
        browser.close()


if __name__ == "__main__":
    main((sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000").rstrip("/"))
