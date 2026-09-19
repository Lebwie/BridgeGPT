import os
import sys
import json
import time
import argparse
from pathlib import Path
from playwright.sync_api import sync_playwright

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.json"
PROFILES_DIR = BASE_DIR / "browser_profiles"

def get_brave_path():
    candidates = [
        r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
        r"C:\Program Files (x86)\BraveSoftware\Brave-Browser\Application\brave.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\BraveSoftware\Brave-Browser\Application\brave.exe")
    ]
    for p in candidates:
        if os.path.exists(p):
            return p
    return None

def load_config() -> dict:
    if CONFIG_PATH.exists():
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}

def save_config(cfg: dict):
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)

def get_active_account() -> str:
    cfg = load_config()
    return cfg.get("active_account", "account_1")

def set_active_account(account_id: str):
    cfg = load_config()
    target_dir = f"browser_profiles/{account_id}"
    (PROFILES_DIR / account_id).mkdir(parents=True, exist_ok=True)

    cfg["active_account"] = account_id
    cfg["browser_profile_dir"] = target_dir

    # Maintain per-account metadata
    if "accounts" not in cfg:
        cfg["accounts"] = {}
    if account_id not in cfg["accounts"]:
        cfg["accounts"][account_id] = {
            "name": f"Account {account_id.replace('account_', '')}",
            "profile_dir": target_dir
        }

    save_config(cfg)

    # Also keep root browser_profile directory in sync by copying or creating junction if needed
    print(f"✅ Active account switched to: {account_id.upper()} ({target_dir})")

def is_account_logged_in(account_id: str) -> bool:
    """Checks if cookies/storage exist in the account profile."""
    profile_path = PROFILES_DIR / account_id / "Default"
    if not profile_path.exists():
        return False
    # Check if Network/Cookies or Cookies file exists
    cookie_files = list(profile_path.glob("*Cookie*")) + list(profile_path.glob("Network/Cookies*"))
    return len(cookie_files) > 0

def launch_login_browser(account_id: str):
    """Opens a dedicated browser window for the specified account."""
    target_dir = PROFILES_DIR / account_id
    target_dir.mkdir(parents=True, exist_ok=True)

    brave_exe = get_brave_path()
    browser_name = "Brave Browser" if brave_exe else "Chromium"

    print("\n" + "="*65)
    print(f"  🔐 ChatGPT Login Window — {account_id.upper()}")
    print("="*65)
    print(f"  🌐 Browser          : {browser_name}")
    print(f"  📂 Profile Directory: {target_dir}")
    print("="*65)
    print("  👉 Log into your ChatGPT account in the browser window.")
    print("  ⚡ Your login session will be permanently saved for this account.")
    print("  👉 When finished, simply close the browser window.\n")

    with sync_playwright() as p:
        launch_kwargs = {
            "user_data_dir": str(target_dir),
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
            context = p.chromium.launch_persistent_context(**launch_kwargs)
        except Exception as e:
            print(f"⚠️ Fallback to default Chromium: {e}")
            launch_kwargs.pop("executable_path", None)
            launch_kwargs.pop("channel", None)
            context = p.chromium.launch_persistent_context(**launch_kwargs)

        page = context.pages[0] if context.pages else context.new_page()
        page.goto("https://chatgpt.com/", timeout=60000)

        try:
            while len(context.pages) > 0:
                time.sleep(1)
        except KeyboardInterrupt:
            print("\nClosing browser...")
        finally:
            try:
                context.close()
            except Exception:
                pass

    print(f"\n✅ Session for {account_id.upper()} saved successfully!")

def interactive_menu():
    while True:
        active = get_active_account()
        acc1_status = "🟢 Logged In" if is_account_logged_in("account_1") else "🟡 Needs Login"
        acc2_status = "🟢 Logged In" if is_account_logged_in("account_2") else "🟡 Needs Login"

        print("\n" + "="*65)
        print("  👥 DUAL-AI CHATGPT ACCOUNT MANAGER")
        print("="*65)
        print(f"  🎯 CURRENTLY ACTIVE: [{active.upper()}]")
        print("="*65)
        print(f"  [1] ⚡ Switch to Account 1 ({acc1_status})" + (" <-- ACTIVE" if active == "account_1" else ""))
        print(f"  [2] ⚡ Switch to Account 2 ({acc2_status})" + (" <-- ACTIVE" if active == "account_2" else ""))
        print("  ---------------------------------------------------------------")
        print("  [3] 🔑 Open Login Window for Account 1")
        print("  [4] 🔑 Open Login Window for Account 2")
        print("  [0] ❌ Exit")
        print("="*65)

        choice = input("  Select an option [0-4]: ").strip()

        if choice == "1":
            set_active_account("account_1")
            print("  🚀 All /gpt and /gptdeep queries will now use Account 1!")
            break
        elif choice == "2":
            set_active_account("account_2")
            if not is_account_logged_in("account_2"):
                print("\n  ⚠️ Account 2 has not been logged in yet.")
                launch_now = input("  Would you like to open the login window now? (Y/N): ").strip().lower()
                if launch_now in ["y", "yes", ""]:
                    launch_login_browser("account_2")
            print("  🚀 All /gpt and /gptdeep queries will now use Account 2!")
            break
        elif choice == "3":
            launch_login_browser("account_1")
        elif choice == "4":
            launch_login_browser("account_2")
        elif choice == "0":
            break
        else:
            print("  Invalid selection. Please try again.")

def main():
    parser = argparse.ArgumentParser(description="Dual-AI ChatGPT Account Manager")
    parser.add_argument("--switch", choices=["1", "2", "account_1", "account_2"], help="Switch active account")
    parser.add_argument("--login", choices=["1", "2", "account_1", "account_2"], help="Open login window for account")
    parser.add_argument("--status", action="store_true", help="Print active account status")

    args = parser.parse_args()

    if args.status:
        active = get_active_account()
        print(f"Active Account: {active}")
        print(f"Account 1 Status: {'Logged In' if is_account_logged_in('account_1') else 'Needs Login'}")
        print(f"Account 2 Status: {'Logged In' if is_account_logged_in('account_2') else 'Needs Login'}")
        return

    if args.switch:
        acc = f"account_{args.switch}" if args.switch in ["1", "2"] else args.switch
        set_active_account(acc)
        return

    if args.login:
        acc = f"account_{args.login}" if args.login in ["1", "2"] else args.login
        launch_login_browser(acc)
        return

    interactive_menu()

if __name__ == "__main__":
    main()
