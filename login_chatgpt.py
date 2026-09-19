import os
import sys
import time
from playwright.sync_api import sync_playwright

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
profile_dir = os.path.join(BASE_DIR, "browser_profile")
os.makedirs(profile_dir, exist_ok=True)

def get_brave_path():
    brave_paths = [
        r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
        r"C:\Program Files (x86)\BraveSoftware\Brave-Browser\Application\brave.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\BraveSoftware\Brave-Browser\Application\brave.exe")
    ]
    for path in brave_paths:
        if os.path.exists(path):
            return path
    return None

brave_exe = get_brave_path()
browser_name = "Brave Browser" if brave_exe else "Chromium"

print("=========================================================")
print("🔑 ChatGPT Persistent Login Window")
print("=========================================================")
print(f"🌐 Using Browser     : {browser_name}")
if brave_exe:
    print(f"📍 Executable        : {brave_exe}")
print(f"📂 Profile Location  : {profile_dir}")
print("=========================================================")
print("👉 Please log into your ChatGPT account in the browser window.")
print("⚡ Your login session and cookies will be permanently saved.")
print("👉 When you are done logging in, simply close the browser window.\n")

with sync_playwright() as p:
    launch_kwargs = {
        "user_data_dir": profile_dir,
        "headless": False,
        "args": [
            "--disable-blink-features=AutomationControlled",
            "--start-maximized"
        ],
        "viewport": None
    }

    if brave_exe:
        launch_kwargs["executable_path"] = brave_exe
    else:
        launch_kwargs["channel"] = "chrome"

    try:
        browser_context = p.chromium.launch_persistent_context(**launch_kwargs)
    except Exception as e:
        print(f"⚠️ Fallback to default Chromium: {e}")
        launch_kwargs.pop("executable_path", None)
        launch_kwargs.pop("channel", None)
        browser_context = p.chromium.launch_persistent_context(**launch_kwargs)

    page = browser_context.pages[0] if browser_context.pages else browser_context.new_page()
    page.goto("https://chatgpt.com/", timeout=60000)

    try:
        while len(browser_context.pages) > 0:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nClosing browser...")
    finally:
        try:
            browser_context.close()
        except Exception:
            pass

print("✅ Login session saved successfully!")
