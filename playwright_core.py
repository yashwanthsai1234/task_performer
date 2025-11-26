"""
Core Playwright utilities with smart screenshot detection and modal handling
"""
import asyncio
import json
from pathlib import Path
from typing import Optional, Dict, List, Tuple
from datetime import datetime

from playwright.async_api import async_playwright, Browser, BrowserContext, Page, TimeoutError
from rich.console import Console

from config import Config
from app_config import AppConfig, LINEAR_CONFIG

console = Console()

class WebBrowser:
    """Smart browser controller with intelligent screenshot capture"""

    def __init__(self, app_config: AppConfig = None):
        self.app_config = app_config or LINEAR_CONFIG
        self.cookie_file = self.app_config.cookie_file
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None
        self.page: Optional[Page] = None
        self.playwright = None
        self.screenshots: List[Dict] = []
        self.screenshot_counter = 0

    async def initialize(self) -> None:
        """Initialize browser with cookie persistence"""
        console.print("[cyan]Initializing browser...[/cyan]")

        self.playwright = await async_playwright().start()
        self.browser = await self.playwright.chromium.launch(
            headless=Config.HEADLESS,
            args=[
                '--disable-blink-features=AutomationControlled',
                '--disable-dev-shm-usage',
                '--no-sandbox'
            ]
        )

        # Load cookies if available
        storage_state = None
        if self.cookie_file.exists():
            console.print(f"[green]Found saved cookies: {self.cookie_file}[/green]")
            with open(self.cookie_file, 'r') as f:
                storage_state = json.load(f)

        self.context = await self.browser.new_context(
            viewport={'width': Config.VIEWPORT_WIDTH, 'height': Config.VIEWPORT_HEIGHT},
            storage_state=storage_state,
            user_agent='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
        )

        self.page = await self.context.new_page()
        self.page.set_default_timeout(Config.DEFAULT_TIMEOUT)

        console.print("[green]Browser initialized![/green]")

    async def save_cookies(self) -> None:
        """Save browser cookies for persistence"""
        try:
            storage_state = await self.context.storage_state()
            self.cookie_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self.cookie_file, 'w') as f:
                json.dump(storage_state, f, indent=2)
            console.print(f"[green]✓ Cookies saved to {self.cookie_file}[/green]")
        except Exception as e:
            console.print(f"[yellow]Failed to save cookies: {e}[/yellow]")

    def _is_workspace_url(self, url: str) -> bool:
        """Check if URL is a workspace page (not homepage/login)"""
        # Common workspace URL patterns across different apps
        workspace_indicators = ['/team/', '/issue/', '/inbox', '/project/', '/workspace/', '/page/', '/doc/']

        # Check if any workspace indicator is in URL
        is_workspace = any(indicator in url for indicator in workspace_indicators)

        # Make sure it's not login/auth
        is_auth = any(keyword in url for keyword in ['/login', '/auth', '/verify', '/sign'])

        return is_workspace and not is_auth

    async def do_manual_login(self, task_name: str) -> bool:
        """Perform manual login flow - wait for user to complete login"""
        console.print("\n[yellow]═══════════════════════════════════════════════════════════[/yellow]")
        console.print("[bold yellow]MANUAL LOGIN REQUIRED[/bold yellow]")
        console.print("[yellow]═══════════════════════════════════════════════════════════[/yellow]")
        console.print("[cyan]Please complete your login in the browser[/cyan]")
        console.print("[cyan]Agent will automatically detect when you're logged in[/cyan]")
        console.print("[yellow]═══════════════════════════════════════════════════════════[/yellow]\n")

        login_seen = False

        # Wait until we see /login in URL
        console.print("[dim]Waiting for login page to load...[/dim]")
        while not login_seen:
            current_url = self.page.url
            if "/login" in current_url:
                login_seen = True
                console.print("[green]✓ Login page detected[/green]")

                # Take screenshot of login page
                console.print("[cyan]Taking screenshot of login page...[/cyan]")
                login_screenshot = await self.smart_screenshot(
                    reason="Login page",
                    task_name=task_name,
                    wait_for_stability=True
                )
                if login_screenshot:
                    login_screenshot["caption"] = f"{self.app_config.name} login page - Email/password authentication form"
                    self.screenshots[-1] = login_screenshot

                console.print("[cyan]Please enter your credentials...[/cyan]\n")
            else:
                await asyncio.sleep(2)

        # Wait until we're past /login
        console.print("[dim]Waiting for login to complete...[/dim]")
        while "/login" in self.page.url:
            await asyncio.sleep(2)

        console.print(f"[green]✓ Login completed! Now at: {self.page.url}[/green]\n")

        # Save cookies after successful login
        await self.save_cookies()

        return True

    async def navigate_to_app(self, task_name: str) -> bool:
        """Navigate to app and handle login if needed with retry logic"""
        try:
            # Step 1: Go to homepage
            console.print(f"[cyan]Navigating to homepage: {self.app_config.base_url}...[/cyan]")
            await self.page.goto(self.app_config.base_url, wait_until="domcontentloaded", timeout=60000)
            await asyncio.sleep(3)

            # Step 2: Take screenshot of homepage
            console.print("[cyan]Taking screenshot of homepage...[/cyan]")
            homepage_screenshot = await self.smart_screenshot(
                reason="Homepage - checking if cookies auto-logged in",
                task_name=task_name,
                wait_for_stability=True
            )
            # Add caption manually since visual reasoner won't analyze this
            if homepage_screenshot:
                homepage_screenshot["caption"] = f"{self.app_config.name} homepage - Checking login state with cookies"
                self.screenshots[-1] = homepage_screenshot  # Update in list

            # Step 3: Wait 10 seconds on homepage
            console.print("[dim]Viewing homepage for 10 seconds...[/dim]")
            await asyncio.sleep(10)

            # Vision check will happen in agent.py BEFORE deciding whether to navigate to /login
            # If vision sees workspace → Already logged in, proceed with task
            # If vision sees homepage/login → Navigate to /login for manual login

            return True

        except Exception as e:
            console.print(f"[red]Navigation error: {e}[/red]")
            return False

    async def smart_screenshot(
        self,
        reason: str,
        task_name: str,
        wait_for_stability: bool = True
    ) -> Dict:
        """
        Take screenshot with smart timing and DOM stability detection

        Args:
            reason: Why this screenshot is being taken
            task_name: Name of the current task
            wait_for_stability: Whether to wait for DOM to stabilize
        """
        try:
            if wait_for_stability:
                await self.wait_for_dom_stability()

            # Generate filename
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            self.screenshot_counter += 1
            filename = f"step_{self.screenshot_counter:02d}_{timestamp}.png"

            # Save to dataset/{app}/{task_name}/
            app_name = self.app_config.name.lower()
            # Sanitize task_name to create valid directory name
            safe_task_name = task_name.lower().replace(" ", "_").replace("/", "_").replace("\\", "_")
            task_dir = Config.DATASET_DIR / app_name / safe_task_name
            task_dir.mkdir(parents=True, exist_ok=True)

            screenshot_path = task_dir / filename

            # Capture screenshot
            await self.page.screenshot(
                path=str(screenshot_path),
                full_page=False,
                type=Config.SCREENSHOT_FORMAT
            )

            # Capture metadata
            screenshot_data = {
                "number": self.screenshot_counter,
                "filename": filename,
                "path": str(screenshot_path),
                "reason": reason,
                "timestamp": timestamp,
                "url": self.page.url,
                "title": await self.page.title(),
                "viewport": await self.get_viewport_info()
            }

            self.screenshots.append(screenshot_data)

            console.print(
                f"[green]Screenshot {self.screenshot_counter}: {filename}[/green]"
            )
            console.print(f"[dim]Reason: {reason}[/dim]")

            return screenshot_data

        except Exception as e:
            console.print(f"[red]Screenshot failed: {e}[/red]")
            return {}

    async def wait_for_dom_stability(self, timeout: int = 3000) -> None:
        """
        Wait for DOM to stabilize (no changes for consecutive checks)
        This catches dynamic content, animations, and lazy loading
        """
        stability_checks = 0
        required_stable_checks = 3
        last_html_length = 0

        start_time = asyncio.get_event_loop().time()

        while stability_checks < required_stable_checks:
            # Check if timeout exceeded
            if (asyncio.get_event_loop().time() - start_time) * 1000 > timeout:
                break

            await asyncio.sleep(0.3)

            try:
                current_html = await self.page.content()
                current_length = len(current_html)

                if current_length == last_html_length:
                    stability_checks += 1
                else:
                    stability_checks = 0

                last_html_length = current_length
            except Exception:
                # Page is navigating, wait a bit and continue
                await asyncio.sleep(0.5)
                stability_checks = 0

    async def detect_modal(self) -> Optional[Dict]:
        """
        Detect if a modal/dialog is currently open
        Returns modal info or None
        """
        modal_selectors = [
            'div[role="dialog"]',
            'div[role="alertdialog"]',
            '[class*="modal"]',
            '[class*="Modal"]',
            '[class*="dialog"]',
            '[class*="Dialog"]',
            'aside[class*="side"]',
        ]

        for selector in modal_selectors:
            try:
                modal = await self.page.query_selector(selector)
                if modal and await modal.is_visible():
                    # Get modal info
                    box = await modal.bounding_box()
                    text_content = await modal.inner_text()

                    return {
                        "selector": selector,
                        "visible": True,
                        "position": box,
                        "content_preview": text_content[:200] if text_content else ""
                    }
            except:
                continue

        return None

    async def detect_toast(self) -> Optional[str]:
        """Detect toast notifications"""
        toast_selectors = [
            '[role="status"]',
            '[role="alert"]',
            '[class*="toast"]',
            '[class*="Toast"]',
            '[class*="notification"]',
            '[class*="Notification"]',
        ]

        for selector in toast_selectors:
            try:
                toast = await self.page.query_selector(selector)
                if toast and await toast.is_visible():
                    return await toast.inner_text()
            except:
                continue

        return None

    async def get_viewport_info(self) -> Dict:
        """Get current viewport information"""
        return {
            "url": self.page.url,
            "title": await self.page.title(),
            "modal_present": await self.detect_modal() is not None,
            "toast_message": await self.detect_toast()
        }

    async def get_visible_elements(self) -> List[str]:
        """Get list of visible interactive elements"""
        elements = []

        # Common interactive selectors
        selectors = [
            'button',
            'a[href]',
            'input',
            'textarea',
            '[role="button"]',
            '[role="link"]',
            '[role="menuitem"]'
        ]

        for selector in selectors:
            try:
                els = await self.page.query_selector_all(selector)
                for el in els[:20]:  # Limit to 20 per type
                    if await el.is_visible():
                        text = await el.inner_text() if selector in ['button', 'a[href]'] else ""
                        aria_label = await el.get_attribute('aria-label')
                        label = text or aria_label or selector

                        if label and len(label.strip()) > 0:
                            elements.append(label.strip()[:50])
            except:
                continue

        return elements[:30]  # Return top 30

    async def safe_click(self, selector: str, timeout: int = 5000) -> bool:
        """
        Safely click an element with multiple fallback strategies
        """
        try:
            # Strategy 1: Standard click
            element = await self.page.wait_for_selector(
                selector,
                state="visible",
                timeout=timeout
            )
            await element.click()
            console.print(f"[green]Clicked: {selector}[/green]")
            return True

        except TimeoutError:
            console.print(f"[yellow]Element not found: {selector}[/yellow]")

            # Strategy 2: Try partial text match if selector contains text
            try:
                if "text=" in selector:
                    text = selector.split("text=")[1].strip("\"'")
                    await self.page.click(f"text={text}", timeout=timeout)
                    return True
            except:
                pass

            # Strategy 3: Try clicking by aria-label
            try:
                if "aria-label" in selector:
                    label = selector.split("aria-label=")[1].strip("\"'")
                    await self.page.click(f'[aria-label*="{label}"]', timeout=timeout)
                    return True
            except:
                pass

            return False

        except Exception as e:
            console.print(f"[red]Click failed: {e}[/red]")
            return False

    async def safe_type(self, selector: str, text: str, timeout: int = 5000) -> bool:
        """Safely type text into an input"""
        try:
            element = await self.page.wait_for_selector(
                selector,
                state="visible",
                timeout=timeout
            )
            await element.fill(text)
            console.print(f"[green]Typed '{text}' into: {selector}[/green]")
            return True

        except Exception as e:
            console.print(f"[red]Type failed: {e}[/red]")
            return False

    async def wait_for_navigation_or_change(
        self,
        timeout: int = 10000
    ) -> Tuple[bool, str]:
        """
        Wait for either navigation or significant DOM change
        Returns: (changed, change_type)
        """
        start_url = self.page.url
        start_html = await self.page.content()

        try:
            await asyncio.sleep(1)

            # Check for URL change
            if self.page.url != start_url:
                return True, "navigation"

            # Check for DOM change
            current_html = await self.page.content()
            if len(current_html) != len(start_html):
                return True, "dom_change"

            # Check for modal
            if await self.detect_modal():
                return True, "modal_opened"

            return False, "no_change"

        except Exception as e:
            console.print(f"[yellow]Change detection error: {e}[/yellow]")
            return False, "error"

    async def close(self) -> None:
        """Cleanup browser resources"""
        if self.context:
            await self.context.close()
        if self.browser:
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()

        console.print("[cyan]Browser closed.[/cyan]")

    def get_screenshot_summary(self) -> List[Dict]:
        """Get summary of all screenshots taken"""
        return self.screenshots

    async def export_session_data(self, task_name: str) -> Path:
        """Export session data including screenshots metadata"""
        task_dir = Config.OUTPUT_DIR / task_name.replace(" ", "_").lower()
        session_file = task_dir / "session_data.json"

        session_data = {
            "task": task_name,
            "timestamp": datetime.now().isoformat(),
            "total_screenshots": len(self.screenshots),
            "screenshots": self.screenshots,
            "final_url": self.page.url if self.page else None
        }

        with open(session_file, 'w') as f:
            json.dump(session_data, f, indent=2)

        console.print(f"[green]Session data exported to {session_file}[/green]")
        return session_file
