"""Optional Chromium smoke test against a temporary, simulation-only production server."""
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
PAGES = {
    "Overview": "Farm Operations Overview",
    "Rover Control": "Rover Control",
    "Autonomous Missions": "Autonomous Missions",
    "AI Crop Scanner": "AI Crop Scanner",
    "Disease Library": "Disease Library",
    "Smart Spraying": "Smart Spraying",
    "Field Analytics": "Field Analytics",
    "Hardware Monitor": "Hardware Monitor",
    "AI Model Centre": "AI Model Centre",
    "System Settings": "System Settings",
    "Presentation Mode": "Evaluator Presentation",
    "About AgroBot": "About AgroBot",
}


def main():
    with tempfile.TemporaryDirectory(prefix="agrobot-browser-") as tmp:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        origin = f"http://127.0.0.1:{port}"
        env = dict(os.environ, AGROBOT_SIMULATION_MODE="true", AGROBOT_AUTH_ENABLED="false",
                   AGROBOT_DB_PATH=str(Path(tmp) / "demo.db"),
                   AGROBOT_CAPTURES_DIR=str(Path(tmp) / "captures"),
                   AGROBOT_DATA_DIR=tmp)
        server = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(port)],
            cwd=ROOT / "backend", env=env,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(100):
                try:
                    with urllib.request.urlopen(origin + "/api/health", timeout=0.3) as response:
                        if response.status == 200:
                            break
                except OSError:
                    time.sleep(.1)
            else:
                raise RuntimeError("Simulation server failed to start")
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True)
                page = browser.new_page(viewport={"width": 1440, "height": 900})
                errors = []
                page.on("pageerror", lambda exc: errors.append(str(exc)))
                page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
                page.goto(origin, wait_until="domcontentloaded")
                page.get_by_role("heading", name=PAGES["Overview"], exact=True).wait_for()
                page.wait_for_timeout(1000)
                screenshots = ROOT / "docs" / "screenshots"
                screenshots.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(screenshots / "overview.png"))

                def navigate(label):
                    if page.viewport_size["width"] <= 850:
                        page.get_by_role("button", name="Menu", exact=True).click()
                    page.get_by_role("navigation").get_by_role("button", name=label, exact=True).click()
                    page.get_by_role("heading", name=PAGES[label], exact=True).wait_for()

                for label in PAGES:
                    navigate(label)
                    page.wait_for_timeout(160)
                    assert page.locator("main").count() == 1, label
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), label
                    print("Desktop:", label)
                    if label == "AI Model Centre":
                        page.get_by_text("93.03%", exact=True).first.wait_for()
                        page.screenshot(path=str(screenshots / "model-centre.png"))
                navigate("Rover Control")
                page.get_by_text("Controls enabled", exact=True).wait_for()
                page.keyboard.down("w")
                page.wait_for_timeout(350)
                assert page.request.get(origin + "/api/status").json()["esp32"]["left_speed"] > 0
                page.keyboard.up("w")
                page.wait_for_timeout(650)
                assert page.request.get(origin + "/api/status").json()["esp32"]["left_speed"] == 0

                navigate("Autonomous Missions")
                page.get_by_role("button", name="Start route").click()
                page.get_by_role("button", name="Pause").click()
                page.get_by_role("button", name="Resume").wait_for()
                page.get_by_role("button", name="Resume").click()
                page.get_by_role("button", name="Stop", exact=True).click()

                navigate("AI Crop Scanner")
                page.get_by_label("Held-out dataset example").select_option(index=1)
                page.get_by_role("button", name="Analyze example").click()
                page.get_by_text("Inspection recorded", exact=True).wait_for()
                page.get_by_role("heading", name="Detection history").wait_for()
                page.screenshot(path=str(screenshots / "crop-scanner.png"))
                navigate("Smart Spraying")
                page.get_by_role("button", name="Simulate spray").click()
                state = page.request.get(origin + "/api/status").json()
                assert not state["esp32"]["pump_on"]
                page.get_by_role("button", name="Stop spray").click()
                page.get_by_role("button", name="E-STOP", exact=True).click()
                page.get_by_role("button", name="Reset E-stop").wait_for()
                page.get_by_role("button", name="Reset E-stop").click()
                page.get_by_role("button", name="Toggle light or dark theme").click()
                assert page.locator("html").get_attribute("data-theme") == "light"

                page.wait_for_timeout(4300)
                page.set_viewport_size({"width": 390, "height": 844})
                page.wait_for_timeout(200)
                for label in PAGES:
                    navigate(label)
                    page.wait_for_timeout(120)
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), label
                    print("Mobile:", label)
                    if label == "Overview":
                        page.screenshot(path=str(screenshots / "mobile-overview.png"))
                page.set_viewport_size({"width": 800, "height": 1000})
                navigate("Overview")
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
                page.close()
                browser.close()
                if errors:
                    raise AssertionError("Browser errors: " + repr(errors))
                print("PASS: 12 desktop + 12 mobile routes, tablet overview, motion release, route pause/resume, inference, simulated spray, E-stop/reset, theme; no browser console errors")
        finally:
            server.terminate()
            server.wait(timeout=10)


if __name__ == "__main__":
    main()
