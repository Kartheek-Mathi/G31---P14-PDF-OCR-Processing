import argparse, subprocess, sys, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "CODE" / "cuadgraph" / "app" / "streamlit_app.py"
OUT = ROOT / "EVALUATIONS" / "cuad" / "screenshots" / "streamlit_demo.png"


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--port", type=int, default=8513)
    ap.add_argument("--no-shot", action="store_true"); ap.add_argument("--wait", type=int, default=240)
    a = ap.parse_args()
    url = f"http://127.0.0.1:{a.port}"
    proc = subprocess.Popen([sys.executable, "-m", "streamlit", "run", str(APP), "--server.headless", "true",
                             "--server.port", str(a.port), "--server.address", "127.0.0.1",
                             "--browser.gatherUsageStats", "false"], cwd=str(ROOT),
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        status = None
        for _ in range(60):
            try:
                status = urllib.request.urlopen(url, timeout=5).status; break
            except Exception:
                time.sleep(2)
        print("HTTP", status)
        if status != 200:
            return 1
        if a.no_shot:
            return 0
        from playwright.sync_api import sync_playwright
        OUT.parent.mkdir(parents=True, exist_ok=True)
        with sync_playwright() as p:
            b = p.chromium.launch(headless=True)
            page = b.new_page(viewport={"width": 1500, "height": 1900})
            page.goto(url, wait_until="networkidle")
            page.wait_for_selector("text=Graph neighbourhood", timeout=a.wait * 1000)
            page.wait_for_selector("text=Evidence passages", timeout=a.wait * 1000)
            time.sleep(4)
            page.screenshot(path=str(OUT), full_page=False)
            b.close()
        print("wrote", OUT.relative_to(ROOT))
        return 0
    finally:
        proc.terminate()


if __name__ == "__main__":
    sys.exit(main())
