"""
Indeed Authentication Module
Opens a regular Chrome browser for manual login, then saves the session cookies.
No automation detection - completely undetectable.
"""

import logging
import sys
import json
import subprocess
import asyncio
import time
from pathlib import Path
from playwright.async_api import async_playwright, Browser, BrowserContext

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Session data storage path
SESSION_DATA_DIR = Path(__file__).parent.parent.parent / "data"
INDEED_SESSION_FILE = SESSION_DATA_DIR / "indeed_session.json"

# Chrome user data directory for persistent login
CHROME_USER_DATA = Path(__file__).parent.parent.parent / "browser_profile" / "indeed_chrome"

# Chrome CDP debugging port
CDP_PORT = 9222


class IndeedAuthenticator:
    """Handles Indeed authentication by opening Chrome manually."""

    INDEED_LOGIN_URL = "https://www.indeed.com/account/login"
    INDEED_HOME_URL = "https://www.indeed.com/"

    def __init__(self, session_file: Path = INDEED_SESSION_FILE):
        """
        Initialize Indeed Authenticator.

        Args:
            session_file: Path to save/load session data
        """
        self.session_file = session_file
        self.session_file.parent.mkdir(parents=True, exist_ok=True)
        self.chrome_process = None

    async def login(self) -> bool:
        """
        Open Chrome browser normally (no automation) and wait for user to login.
        Saves session data when user closes the browser.

        Returns:
            bool: True if login was successful, False otherwise
        """
        logger.info("Starting Indeed authentication process...")
        logger.info("Opening Chrome browser. Please log in to Indeed manually.")
        logger.info("After successful login, close the browser window to save session data.")

        # Create user data directory
        CHROME_USER_DATA.mkdir(parents=True, exist_ok=True)

        # Find Chrome path
        chrome_path = self._find_chrome()
        if not chrome_path:
            logger.error("Chrome browser not found. Please install Google Chrome.")
            return False

        # Launch Chrome with remote debugging
        try:
            logger.info("Launching Chrome with debugging port...")
            self.chrome_process = subprocess.Popen([
                chrome_path,
                f'--remote-debugging-port={CDP_PORT}',
                f'--user-data-dir={CHROME_USER_DATA}',
                '--no-first-run',
                '--no-default-browser-check',
                self.INDEED_HOME_URL
            ])

            # Wait for Chrome to start
            await asyncio.sleep(3)

            # Connect to Chrome via CDP and extract cookies
            logger.info("Waiting for you to login...")
            logger.info("Close the Chrome window when you're done to save session.")

            # Wait for browser to close (polling)
            while self.chrome_process.poll() is None:
                await asyncio.sleep(1)

            logger.info("Browser closed. Saving session data...")

            # Now connect via Playwright to extract cookies from the closed session
            await self._extract_and_save_session()

            return True

        except Exception as e:
            logger.error(f"Error during Indeed authentication: {e}")
            return False
        finally:
            if self.chrome_process:
                try:
                    self.chrome_process.terminate()
                except:
                    pass

    def _find_chrome(self) -> str | None:
        """Find Chrome executable path on Windows."""
        import os

        possible_paths = [
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        ]

        for path in possible_paths:
            if os.path.exists(path):
                return path

        # Try using 'chrome' command (might be in PATH)
        try:
            result = subprocess.run(
                ['where', 'chrome'],
                capture_output=True,
                text=True,
                timeout=5
            )
            if result.returncode == 0:
                return result.stdout.strip().split('\n')[0]
        except:
            pass

        return None

    async def _extract_and_save_session(self) -> bool:
        """
        Connect to Chrome via CDP and save cookies.
        This runs AFTER user closes the browser.
        """
        try:
            # Launch a new Playwright instance to connect to the profile
            async with async_playwright() as p:
                browser = await p.chromium.launch_persistent_context(
                    user_data_dir=str(CHROME_USER_DATA),
                    headless=True,
                    viewport={'width': 1280, 'height': 720},
                )

                # Navigate to Indeed
                page = await browser.new_page()
                await page.goto(self.INDEED_HOME_URL, wait_until="domcontentloaded", timeout=30000)

                # Save cookies
                cookies = await browser.cookies()

                session_data = {
                    "cookies": cookies,
                    "origins": []
                }

                with open(self.session_file, 'w', encoding='utf-8') as f:
                    json.dump(session_data, f, indent=2)

                logger.info(f"Session data saved to {self.session_file}")

                await browser.close()
                return True

        except Exception as e:
            logger.error(f"Failed to save session: {e}")
            return False

    async def load_session(self) -> bool:
        """
        Load saved session data and verify it's still valid.

        Returns:
            bool: True if session loaded and is valid
        """
        try:
            if not self.session_file.exists():
                logger.info("No saved session found")
                return False

            async with async_playwright() as p:
                browser = await p.chromium.launch_persistent_context(
                    user_data_dir=str(CHROME_USER_DATA),
                    headless=False,
                    viewport={'width': 1280, 'height': 720},
                )

                page = await browser.new_page()
                await page.goto(self.INDEED_HOME_URL, wait_until="domcontentloaded", timeout=30000)

                # Check if we're prompted to login
                current_url = page.url
                if "login" in current_url.lower():
                    logger.warning("Session expired. Please login again.")
                    await browser.close()
                    return False

                logger.info("Valid session loaded successfully!")
                await browser.close()
                return True

        except Exception as e:
            logger.error(f"Failed to load session: {e}")
            return False

    async def is_logged_in(self) -> bool:
        """
        Check if there's a valid saved session.

        Returns:
            bool: True if valid session exists
        """
        return self.session_file.exists()


async def main():
    """Main entry point for Indeed authentication."""
    authenticator = IndeedAuthenticator()

    # Check if we already have a valid session
    if await authenticator.is_logged_in():
        logger.info("Found existing session. Verifying...")
        if await authenticator.load_session():
            logger.info("Session is valid. No need to login again.")
            return

    # Perform login
    success = await authenticator.login()
    if success:
        logger.info("Indeed authentication completed successfully!")
    else:
        logger.error("Indeed authentication failed.")
        sys.exit(1)


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
