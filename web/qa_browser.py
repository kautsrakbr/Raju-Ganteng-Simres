"""Browser smoke check for the static dashboard and the five-second ad rule."""
from __future__ import annotations

import os
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = os.environ.get("SIMRES_WEB_URL", "http://127.0.0.1:8765/")


def main() -> None:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
        page_errors: list[str] = []
        page.on("pageerror", lambda error: page_errors.append(str(error)))
        response = page.goto(URL, wait_until="networkidle")
        assert response and response.status == 200
        page.wait_for_function("document.querySelector('#metric-grid').textContent.includes('5 × 5')")
        page.wait_for_function("document.querySelectorAll('#popup-layer .popup').length === 1")
        assert page.locator("#popup-layer .popup-timer, #popup-layer .popup-disclaimer").count() == 0
        first = page.locator("#popup-layer .popup").first.bounding_box()
        page.screenshot(path=str(Path(__file__).with_name("preview.png")), full_page=True)

        page.wait_for_function("document.querySelectorAll('#popup-layer .popup').length >= 2", timeout=13000)
        second = page.locator("#popup-layer .popup").nth(1).bounding_box()
        assert first and second and (first["x"], first["y"]) != (second["x"], second["y"])
        page.screenshot(path=str(Path(__file__).with_name("preview-stacked.png")), full_page=True)
        close_button = page.locator("#popup-layer .popup").last.locator(".popup-close")
        x_positions = []
        for _ in range(3):
            box = close_button.bounding_box()
            assert box
            page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
            page.wait_for_timeout(280)
            moved = close_button.bounding_box()
            assert moved
            x_positions.append(moved["x"])
        assert x_positions[0] < x_positions[1] and x_positions[2] < x_positions[1]
        close_button.click(timeout=3000)
        assert page.locator("#popup-layer .popup").count() == 0
        assert page.locator("body").evaluate("element => element.classList.contains('ad-peace')")
        assert page.locator(".ad-rail").first.evaluate("element => getComputedStyle(element).visibility") == "hidden"
        page.evaluate("document.querySelector('.ad-trigger').click()")
        assert page.locator("#popup-layer .popup").count() == 0
        page.wait_for_timeout(9000)
        assert page.locator("#popup-layer .popup").count() == 0
        page.wait_for_function("document.querySelectorAll('#popup-layer .popup').length === 1", timeout=2500)
        assert not page.locator("body").evaluate("element => element.classList.contains('ad-peace')")
        page.locator("#preset-select").select_option("25x25")
        assert page.locator("#metric-grid").inner_text().find("25 × 25") >= 0
        page.locator("[data-field='water']").click()
        assert "active" in page.locator("[data-field='water']").get_attribute("class")
        assert not page_errors, page_errors
        mobile = browser.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=1)
        mobile.goto(URL, wait_until="networkidle")
        mobile.wait_for_function("document.querySelector('#metric-grid').textContent.includes('5 × 5')")
        assert mobile.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 2")
        mobile.close()
        browser.close()
        print("Browser QA passed: simulator, popup stacking, clickable X, 10-second ad-free break, mobile width.")


if __name__ == "__main__":
    main()
