import os
import sys
import time
import contextlib
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from playwright.sync_api import sync_playwright

try:
    import fcntl
except ImportError:
    fcntl = None

from dualai.config import BridgeConfig
from dualai.utils.logger import Logger
from dualai.utils.text_cleaner import TextCleaner

# Ensure UTF-8 console output on Windows
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

def get_brave_path() -> Optional[str]:
    """Auto-detects Brave Browser installation on Windows."""
    candidates = [
        r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
        r"C:\Program Files (x86)\BraveSoftware\Brave-Browser\Application\brave.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\BraveSoftware\Brave-Browser\Application\brave.exe")
    ]
    for p in candidates:
        if os.path.exists(p):
            return p
    return None

class ChatGPTBrowser:
    """Manages persistent browser automation for ChatGPT with zero truncation."""
    def __init__(self, config: Optional[BridgeConfig] = None):
        self.config = config or BridgeConfig.load()
        self.base_dir = Path(__file__).resolve().parent.parent
        self.profile_dir = self.base_dir / self.config.browser_profile_dir
        self.profile_dir.mkdir(parents=True, exist_ok=True)
        self.brave_exe = get_brave_path()
        self.last_turns: List[Dict[str, Any]] = []

    @contextlib.contextmanager
    def _profile_lock(self):
        """Serializes browser_profile access across local processes on POSIX systems."""
        if fcntl is None:
            yield
            return
        lock_path = self.profile_dir / ".dualai_browser.lock"
        lock_file = open(lock_path, "w", encoding="utf-8")
        try:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
            yield
        finally:
            try:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
            finally:
                lock_file.close()

    def _launch_context(self, playwright):
        launch_args = {
            "user_data_dir": str(self.profile_dir),
            "headless": self.config.headless_browser,
            "args": [
                "--disable-blink-features=AutomationControlled",
                "--start-maximized"
            ],
            "permissions": ["clipboard-read", "clipboard-write"],
            "viewport": None
        }
        if self.brave_exe:
            launch_args["executable_path"] = self.brave_exe
        else:
            launch_args["channel"] = "chrome"

        try:
            return playwright.chromium.launch_persistent_context(**launch_args)
        except Exception:
            launch_args.pop("executable_path", None)
            launch_args.pop("channel", None)
            return playwright.chromium.launch_persistent_context(**launch_args)

    def _navigate_to_thread(self, context):
        page = context.pages[0] if context.pages else context.new_page()
        target_url = self.config.chatgpt_url or "https://chatgpt.com/"
        Logger.info(f"Navigating to conversation thread: {target_url}")
        try:
            page.goto(target_url, timeout=60000)
        except Exception as e:
            Logger.warn(f"Page load warning (continuing): {e}")

        time.sleep(3)
        self._dismiss_popups(page)
        return page

    @staticmethod
    def classify_sender(role: str, text: str) -> str:
        """Distinguishes Gemini Bridge prompts, Krishna's direct browser messages, and GPT replies."""
        if role == "assistant":
            return "GPT"
        if text.lstrip().startswith("GEMINI:"):
            return "GEMINI"
        return "KRISHNA"

    def _extract_turns(self, page) -> List[Dict[str, Any]]:
        """Extracts ordered conversation turns from the active ChatGPT thread DOM."""
        extract_turns_script = """() => {
            // Strategy 1: Classic [data-message-author-role] elements
            const roleNodes = Array.from(document.querySelectorAll('[data-message-author-role]'));
            if (roleNodes.length > 0) {
                return roleNodes.map((el) => {
                    const role = el.getAttribute('data-message-author-role') || 'unknown';
                    const contentEl = role === 'assistant'
                        ? (el.querySelector('.markdown') || el)
                        : (el.querySelector('.whitespace-pre-wrap') || el);
                    const text = (contentEl.innerText || contentEl.textContent || '').trim();
                    return { role, text };
                }).filter(item => item.text.length > 0);
            }

            // Strategy 2: Modern ChatGPT [data-turn-key] turn wrappers
            const turnWrappers = Array.from(document.querySelectorAll('[data-turn-key]'));
            if (turnWrappers.length > 0) {
                const items = [];
                for (const wrapper of turnWrappers) {
                    const userEl = wrapper.querySelector('[data-content-search-unit-key$=":user"], [data-chatgpt-search-unit-key$=":user"]');
                    const userText = userEl ? (userEl.innerText || userEl.textContent || '').trim() : '';
                    if (userText) {
                        items.push({ role: 'user', text: userText });
                    }

                    const fullText = (wrapper.innerText || '').replace(/\\r\\n/g, '\\n');
                    const marker = 'ChatGPT said:';
                    const markerIdx = fullText.indexOf(marker);
                    if (markerIdx !== -1) {
                        let assistantText = fullText.slice(markerIdx + marker.length).trim();
                        if (assistantText) {
                            items.push({ role: 'assistant', text: assistantText });
                        }
                    } else if (!userText) {
                        const fallback = fullText.replace(/^You said:\\s*/i, '').trim();
                        if (fallback) {
                            items.push({ role: 'user', text: fallback });
                        }
                    }
                }
                if (items.length > 0) return items;
            }

            // Strategy 3: Generic <article> fallback
            const articles = Array.from(document.querySelectorAll('article'));
            return articles.map((el, idx) => {
                const text = (el.innerText || el.textContent || '').trim();
                const role = idx % 2 === 0 ? 'user' : 'assistant';
                return { role, text };
            }).filter(item => item.text.length > 0);
        }"""
        raw_turns = page.evaluate(extract_turns_script) or []
        turns: List[Dict[str, Any]] = []
        for idx, item in enumerate(raw_turns):
            role = item.get("role", "unknown")
            raw_text = item.get("text", "")
            text = (
                TextCleaner.clean_chatgpt_response(raw_text)
                if role == "assistant"
                else raw_text.strip()
            )
            if not text:
                continue
            turns.append({
                "index": idx,
                "role": role,
                "sender": self.classify_sender(role, text),
                "text": text,
            })
        return turns

    def _wait_for_generation_idle(self, page, max_wait: int) -> None:
        stop_btn_selector = "button[data-testid='stop-button'], button[aria-label*='Stop']"
        start_wait = time.time()
        while time.time() - start_wait < max_wait:
            if not page.locator(stop_btn_selector).is_visible():
                time.sleep(1.5)
                if not page.locator(stop_btn_selector).is_visible():
                    break
            time.sleep(1.5)

    def read_thread(
        self,
        limit: int = 10,
        wait_if_generating: bool = True,
        timeout: Optional[int] = None,
    ) -> Tuple[bool, Any]:
        """Read-only thread inspection: fetches recent user/assistant turns without sending a prompt."""
        max_wait = timeout or self.config.standard_timeout
        browser_label = "Brave Browser" if self.brave_exe else "Chromium"
        Logger.info(f"Reading ChatGPT thread ({browser_label})...")

        with self._profile_lock():
            with sync_playwright() as p:
                context = self._launch_context(p)
                try:
                    page = self._navigate_to_thread(context)
                    msg_locator = page.locator(
                        "[data-message-author-role], [data-turn-key], article"
                    ).first
                    try:
                        msg_locator.wait_for(state="attached", timeout=15000)
                    except Exception:
                        self._dismiss_popups(page)
                        try:
                            msg_locator.wait_for(state="attached", timeout=10000)
                        except Exception:
                            return False, "No messages found in the target ChatGPT thread."

                    if wait_if_generating:
                        self._wait_for_generation_idle(page, max_wait)

                    turns = self._extract_turns(page)
                    if not turns:
                        return False, "No readable message turns found in the target ChatGPT thread."

                    # Preserve exact markdown for the latest assistant reply via native Copy button when available
                    try:
                        copy_btns = page.locator("button[aria-label='Copy'], button[data-testid*='copy']").all()
                        if copy_btns:
                            copy_btns[-1].click(force=True)
                            time.sleep(0.5)
                            clip = page.evaluate("navigator.clipboard.readText()")
                            if clip and len(clip.strip()) > 0:
                                cleaned_clip = TextCleaner.clean_chatgpt_response(clip.strip())
                                for t in reversed(turns):
                                    if t["role"] == "assistant":
                                        t["text"] = cleaned_clip
                                        break
                    except Exception:
                        pass

                    if limit > 0:
                        turns = turns[-limit:]
                    return True, turns
                finally:
                    context.close()

    def _dismiss_popups(self, page):
        """Dismiss common onboarding modals, banners, and upgrade prompts."""
        popups = ["Stay logged in", "Dismiss", "Next", "Done", "Okay", "Let's go", "Got it", "Continue", "Accept", "Close"]
        for p in popups:
            try:
                btn = page.locator(f"button:has-text('{p}'), div[role='button']:has-text('{p}')").first
                if btn.is_visible():
                    btn.click()
                    time.sleep(0.3)
            except Exception:
                pass

    def query(self, prompt_text: str, deep_mode: bool = False, timeout: Optional[int] = None) -> Tuple[bool, str]:
        """Submits prompt to ChatGPT and extracts 100% complete, uncompressed, verbatim response."""
        if deep_mode:
            prompt_text = (
                "[SYSTEM DIRECTIVE: DEEP THINKING & MAXIMUM REASONING MODE ENGAGED]\n"
                "Execute an exhaustive, step-by-step chain of analysis. Formally evaluate edge cases, "
                "architectural trade-offs, failure modes, and implementation blueprints before delivering the final solution.\n\n"
                f"{prompt_text}"
            )
            max_wait = timeout or self.config.deep_thinking_timeout
            Logger.deep(f"Submitting query in Deep Thinking Mode (Timeout: {max_wait}s)...")
        else:
            max_wait = timeout or self.config.standard_timeout
            Logger.info(f"Submitting query to ChatGPT (Timeout: {max_wait}s)...")

        browser_label = "Brave Browser" if self.brave_exe else "Chromium"
        Logger.info(f"Launching {browser_label} engine...")

        with self._profile_lock():
            with sync_playwright() as p:
                context = self._launch_context(p)
                try:
                    page = self._navigate_to_thread(context)
                    return self._execute_query_on_page(page, prompt_text, max_wait)
                finally:
                    context.close()

    def _execute_query_on_page(self, page, prompt_text: str, max_wait: int) -> Tuple[bool, str]:
        """Executes prompt injection, send, wait, and extraction on an open thread page."""
        # Locate prompt input
        textarea = page.locator("#prompt-textarea, div[contenteditable='true']").first
        try:
            textarea.wait_for(state="attached", timeout=15000)
        except Exception:
            self._dismiss_popups(page)
            textarea.wait_for(state="attached", timeout=15000)

        # Check for attachments
        bridge_dir = self.base_dir / "bridge"
        attachments_file = bridge_dir / "attachments.json"
        attachment_files = []
        if attachments_file.exists():
            try:
                import json
                with open(attachments_file, "r", encoding="utf-8") as af:
                    attachment_files = json.load(af)
            except Exception as e:
                Logger.warn(f"Error reading attachments.json: {e}")

        single_attachment = bridge_dir / "attachment.png"
        if not attachment_files and single_attachment.exists():
            attachment_files = [str(single_attachment)]

        if attachment_files:
            valid_files = [f for f in attachment_files if os.path.exists(f)]
            if valid_files:
                Logger.info(f"📎 Attaching {len(valid_files)} reference file(s) to ChatGPT...")
                try:
                    file_input = page.locator("input[type='file']").first
                    file_input.set_input_files(valid_files)
                    Logger.info("⏳ Waiting for file upload processing in ChatGPT...")
                    time.sleep(3)
                    # Immediately delete attachment definitions to prevent future prompt pollution
                    if attachments_file.exists():
                        try:
                            os.remove(attachments_file)
                        except Exception:
                            pass
                    if single_attachment.exists():
                        try:
                            os.remove(single_attachment)
                        except Exception:
                            pass
                except Exception as e:
                    Logger.warn(f"File upload warning: {e}")

        textarea.click(force=True)
        time.sleep(0.5)

        # Inject prompt (use clipboard paste for large multi-line prompts to avoid ProseMirror stalls)
        Logger.info("Injecting prompt into ChatGPT input...")
        injected = False
        if len(prompt_text) > 2000:
            try:
                page.evaluate("(text) => navigator.clipboard.writeText(text)", prompt_text)
                textarea.focus()
                paste_mod = "Meta" if sys.platform == "darwin" else "Control"
                page.keyboard.press(f"{paste_mod}+v")
                time.sleep(0.8)
                injected = True
            except Exception as e:
                Logger.warn(f"Clipboard paste fallback: {e}")

        if not injected:
            try:
                textarea.fill(prompt_text)
            except Exception:
                page.keyboard.insert_text(prompt_text)

        time.sleep(1)

        # Count assistant turns before sending to detect NEW response
        assistant_turn_selector = "[data-message-author-role='assistant'], [data-content-search-unit-key$=':assistant']"
        initial_assistant_turns = page.locator(assistant_turn_selector).count()

        # Trigger Send (wait up to 20s if file still uploading)
        send_btn = page.locator("button[data-testid='send-button'], button[aria-label*='Send']").first
        for _ in range(20):
            if send_btn.is_visible() and send_btn.is_enabled():
                break
            time.sleep(1)

        if send_btn.is_visible() and send_btn.is_enabled():
            send_btn.click()
        else:
            page.keyboard.press("Enter")

        Logger.info("Prompt dispatched! Awaiting synthesis...")

        # Wait for generation to start
        time.sleep(2)
        stop_btn_selector = "button[data-testid='stop-button'], button[aria-label*='Stop']"

        for _ in range(20):
            has_stop = page.locator(stop_btn_selector).is_visible()
            turns_now = page.locator(assistant_turn_selector).count()
            if has_stop or turns_now > initial_assistant_turns:
                Logger.info("ChatGPT is actively generating response...")
                break
            time.sleep(1)

        # Wait until generation finishes (Stop button disappears)
        start_wait = time.time()
        self._wait_for_generation_idle(page, max_wait)
        elapsed = time.time() - start_wait
        Logger.success(f"Generation completed in {elapsed:.1f}s! Extracting verbatim report...")
        time.sleep(2)

        # Extract 100% complete verbatim response
        result_text = None

        # Strategy 1: Native Copy Button (guarantees pure, complete markdown across DOM updates)
        try:
            copy_btns = page.locator("button[aria-label='Copy'], button[data-testid*='copy']").all()
            if copy_btns:
                copy_btns[-1].click(force=True)
                time.sleep(0.8)
                clipboard_text = page.evaluate("navigator.clipboard.readText()")
                if clipboard_text and len(clipboard_text.strip()) > 0:
                    result_text = clipboard_text.strip()
                    Logger.info("Extracted complete markdown via native clipboard copy.")
        except Exception as e:
            Logger.warn(f"Clipboard extraction fallback: {e}")

        # Strategy 2: Unified DOM turn extraction fallback
        if not result_text:
            try:
                extracted_turns = self._extract_turns(page)
                for turn in reversed(extracted_turns):
                    if turn.get("role") == "assistant" and turn.get("text"):
                        result_text = turn["text"]
                        break
            except Exception as e:
                Logger.warn(f"DOM extraction fallback: {e}")

        # Strategy 3: Check for Generated Image (DALL-E / GPT Images)
        try:
            images = page.locator("[data-message-author-role='assistant'] img, article img, img[alt*='Generated image']").all()
            if images:
                img_elem = images[-1]
                img_src = img_elem.get_attribute("src")
                if img_src and (img_src.startswith("http") or img_src.startswith("blob:")):
                    import urllib.request
                    img_path = bridge_dir / "generated_image.png"
                    if img_src.startswith("http"):
                        urllib.request.urlretrieve(img_src, str(img_path))
                        Logger.success(f"Saved raw generated image binary to {img_path} ({img_path.stat().st_size} bytes)!")
        except Exception as e:
            Logger.warn(f"Image extraction notice: {e}")

        try:
            self.last_turns = self._extract_turns(page)
        except Exception:
            self.last_turns = []

        if result_text:
            cleaned = TextCleaner.clean_chatgpt_response(result_text)
            return True, cleaned
        return False, "Failed to extract response text from ChatGPT page."
