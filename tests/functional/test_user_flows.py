"""
Functional (end-to-end) tests: a real browser uses the real app.
All three services and PostgreSQL must be running.

Locators use stable ids (id="place-order") rather than CSS classes or text,
so restyling the UI does not break the tests.
"""
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait


def wait(driver, seconds=10):
    return WebDriverWait(driver, seconds)


def test_home_page_shows_products(driver, base_url):
    driver.get(base_url + "/")
    assert "NovaCart" in driver.title
    cards = driver.find_elements(By.CSS_SELECTOR, "#product-grid .product-card")
    assert len(cards) >= 3, "expected at least 3 products on the home page"


def test_search_filters_products(driver, base_url):
    driver.get(base_url + "/")
    box = driver.find_element(By.ID, "search-input")
    box.clear()
    box.send_keys("drone")
    driver.find_element(By.ID, "search-button").click()
    wait(driver).until(EC.text_to_be_present_in_element((By.TAG_NAME, "h2"), "drone"))
    names = [c.get_attribute("data-name") for c in driver.find_elements(By.CSS_SELECTOR, ".product-card")]
    assert names == ["Quasar Drone"]


def test_open_product_and_place_order(driver, base_url):
    """The main user journey: shop -> product -> order -> confirmation on Orders page."""
    driver.get(base_url + "/")
    driver.find_element(By.ID, "product-1").click()
    wait(driver).until(EC.presence_of_element_located((By.ID, "place-order")))
    assert driver.find_element(By.ID, "product-name").text == "Aurora Headphones"

    qty = driver.find_element(By.ID, "quantity")
    qty.clear()
    qty.send_keys("2")
    driver.find_element(By.ID, "place-order").click()

    success = wait(driver).until(EC.visibility_of_element_located((By.ID, "order-success")))
    assert "confirmed" in success.text.lower()
    table = driver.find_element(By.ID, "orders-table")
    assert "Aurora Headphones" in table.text


def test_ordering_more_than_stock_shows_error(driver, base_url):
    driver.get(base_url + "/product/8")          # Pulsar Webcam, seeded with 3 in stock
    qty = driver.find_element(By.ID, "quantity")
    qty.clear()
    qty.send_keys("50")
    driver.find_element(By.ID, "place-order").click()
    error = wait(driver).until(EC.visibility_of_element_located((By.ID, "order-error")))
    assert "left in stock" in error.text


def test_status_page_all_services_healthy(driver, base_url):
    driver.get(base_url + "/status")
    for key in ("frontend", "catalog", "order", "database"):
        card = driver.find_element(By.ID, f"status-{key}")
        assert card.get_attribute("data-status") == "ok", f"{key} is not healthy"


def test_navigation_links(driver, base_url):
    driver.get(base_url + "/")
    driver.find_element(By.ID, "nav-orders").click()
    wait(driver).until(EC.url_contains("/orders"))
    driver.find_element(By.ID, "nav-status").click()
    wait(driver).until(EC.url_contains("/status"))
    driver.find_element(By.ID, "brand").click()
    wait(driver).until(EC.presence_of_element_located((By.ID, "product-grid")))
