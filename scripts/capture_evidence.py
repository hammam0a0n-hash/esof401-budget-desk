"""Optional: real browser screenshots of deployed services (requires Playwright)."""
from pathlib import Path
from playwright.sync_api import sync_playwright
Path('evidence').mkdir(exist_ok=True)
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
    page=browser.new_page(viewport={'width':1440,'height':1000},device_scale_factor=1)
    page.goto('http://127.0.0.1:8080/')
    page.wait_for_timeout(1500)
    page.screenshot(path='evidence/app.png',full_page=True)
    page.goto('http://127.0.0.1:3000/d/budget-desk-esof401/budget-desk')
    page.wait_for_timeout(12000)
    page.screenshot(path='evidence/grafana.png',full_page=True)
    page.goto('http://127.0.0.1:9090/targets')
    page.wait_for_timeout(2000)
    page.screenshot(path='evidence/prometheus-targets.png',full_page=True)
    browser.close()
