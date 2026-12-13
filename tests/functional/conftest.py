"""
Selenium setup for the functional tests.

Two ways to run:
  * In Jenkins: SELENIUM_URL=http://selenium:4444  BASE_URL=http://frontend:5000
    -> drives the Chrome inside the selenium/standalone-chrome container
  * On your laptop: leave SELENIUM_URL unset, BASE_URL=http://localhost:5000
    -> starts a local headless Chrome
"""
import os
import time
from pathlib import Path

import pytest
import requests
from selenium import webdriver

BASE_URL = os.getenv("BASE_URL", "http://localhost:5000").rstrip("/")
SELENIUM_URL = os.getenv("SELENIUM_URL")
SCREENSHOT_DIR = Path(os.getenv("SCREENSHOT_DIR", "reports/screenshots"))


def wait_for(url: str, timeout: int = 120) -> None:
    """Block until url answers 200. Containers need a few seconds to start."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if requests.get(url, timeout=3).status_code == 200:
                return
        except requests.RequestException:
            pass
        time.sleep(2)
    raise RuntimeError(f"{url} did not become ready within {timeout}s")


@pytest.fixture(scope="session")
def base_url() -> str:
    wait_for(f"{BASE_URL}/healthz")
    wait_for(f"{BASE_URL}/status")
    return BASE_URL


@pytest.fixture(scope="session")
def driver():
    options = webdriver.ChromeOptions()
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--window-size=1366,900")
    if SELENIUM_URL:
        wait_for(f"{SELENIUM_URL}/status")
        drv = webdriver.Remote(command_executor=SELENIUM_URL, options=options)
    elif os.getenv("CHROMEDRIVER"):            # optional: a specific chromedriver binary
        from selenium.webdriver.chrome.service import Service
        drv = webdriver.Chrome(service=Service(os.environ["CHROMEDRIVER"]), options=options)
    else:
        drv = webdriver.Chrome(options=options)  # Selenium Manager finds a driver itself
    drv.implicitly_wait(2)
    yield drv
    drv.quit()


# ---------------------------------------------------------------------------
# Screenshot on failure.
# pytest calls this hook after each phase of every test. When the "call"
# phase (the test body) failed, we save what the browser was showing.
# Jenkins archives reports/screenshots/*.png as build artifacts.
# ---------------------------------------------------------------------------
@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if report.when == "call" and report.failed:
        drv = item.funcargs.get("driver")
        if drv is not None:
            SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
            path = SCREENSHOT_DIR / f"{item.name}.png"
            drv.save_screenshot(str(path))
            print(f"\n[screenshot saved] {path}")
