"""
LinkedIn Job Scraper - Opens 3 search URLs based on parsed resume
"""

import asyncio
import urllib.parse
from pathlib import Path
from playwright.async_api import async_playwright
from playwright_stealth import Stealth


class LinkedInJobScraper:
    """Opens LinkedIn job search URLs based on user preferences."""

    LINKEDIN_JOBS_URL = "https://www.linkedin.com/jobs/search/"

    def __init__(self, session_file: Path = None):
        self.session_file = session_file or Path(__file__).parent.parent.parent / "data" / "linkedin_session.json"

    LOCATIONS = {
        "1": {"name": "Bengaluru", "id": "105214831"},
        "2": {"name": "Hyderabad", "id": "105556991"},
        "3": {"name": "Pune Division", "id": "113968072"},
        "4": {"name": "Chennai", "id": "106164952"},
        "5": {"name": "Bengaluru East", "id": "104869687"},
        "6": {"name": "Noida", "id": "106888327"},
        "7": {"name": "Mumbai", "id": "103671728"},
        "8": {"name": "Pune City", "id": "101716408"},
        "9": {"name": "Jaipur", "id": "107704894"},
        "10": {"name": "Kolkata", "id": "110308773"},
        "11": {"name": "Bangalore Urban", "id": "115873252"},
        "12": {"name": "Bhopal", "id": "104878698"},
    }

    def ask_locations(self) -> list[str]:
        """Ask user to select locations. Returns empty list if ALL selected."""
        print("\n=== LOCATIONS ===")
        for num, loc in self.LOCATIONS.items():
            print(f"{num}. {loc['name']}")
        print("A. Select All (All India)")

        choice = input("\nSelect (comma separated, e.g., 1,7 or 'A'): ").strip().upper()

        if choice == "A":
            return []  # Empty = LinkedIn handles it

        selected = []
        for c in choice.split(","):
            c = c.strip()
            if c in self.LOCATIONS:
                selected.append(self.LOCATIONS[c]["id"])

        return selected

    def ask_time_period(self) -> str:
        """Ask user to select time period."""
        print("\n=== TIME PERIOD ===")
        print("1. Past 24 hours")
        print("2. Past week")
        print("3. Anytime")

        choice = input("\nSelect (1, 2, or 3): ").strip()

        if choice == "2":
            return "r604800"  # 7 days
        elif choice == "3":
            return ""  # No filter
        else:
            return "r86400"  # 24 hours (default)

    def get_experience_filter(self, experience: str) -> str:
        """Get experience level filter based on user experience."""
        if experience == "fresher":
            return "1,2"  # Internship, Entry level
        elif "1 year" in experience:
            return "1,2,3"  # Internship, Entry, Associate
        elif "2 year" in experience:
            return "2,3,4"  # Entry, Associate, Mid-Senior
        elif "3 year" in experience:
            return "3,4,5"  # Associate, Mid-Senior, Director
        else:
            return "1,2,3,4,5,6"  # All levels

    def build_url(self, role: str, experience: str, time_period: str, locations: list) -> str:
        """Build LinkedIn job search URL."""
        params = {
            "keywords": role,
            "geoId": "102713980",  # India
            "sortBy": "R",
            "start": "0",
        }

        # Add time period filter
        if time_period:
            params["f_TPR"] = time_period

        # Add experience filter
        exp_filter = self.get_experience_filter(experience)
        params["f_E"] = exp_filter

        # Add location filter
        if locations:
            params["f_PP"] = ",".join(locations)

        query_string = urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
        return f"{self.LINKEDIN_JOBS_URL}?{query_string}"

    async def open_linkedin_jobs(self, parsed_resume: dict):
        """
        Generate 3 URLs and open them in LinkedIn browser.
        """
        queries = parsed_resume.get('search_queries', [])
        if not queries:
            print("No search queries found.")
            return

        # Ask user preferences
        print("\n" + "="*50)
        print("LINKEDIN JOB SEARCH PREFERENCES")
        print("="*50)

        time_period = self.ask_time_period()
        location_ids = self.ask_locations()

        # Build 3 URLs
        urls = []
        for q in queries[:3]:
            url = self.build_url(q['role'], q['experience'], time_period, location_ids)
            location_name = ", ".join([
                loc["name"] for loc in self.LOCATIONS.values() 
                if loc["id"] in location_ids
            ]) if location_ids else "All India"
            urls.append({"role": q['role'], "url": url, "location": location_name})

        print("\n" + "="*60)
        print("GENERATED LINKEDIN JOB SEARCH LINKS")
        print("="*60)

        for i, item in enumerate(urls, 1):
            print(f"\n{i}. {item['role']} ({item['location']})")
            print(f"   {item['url']}")

        # Open all in browser
        print("\n\nOpening LinkedIn jobs pages...")
        await self._open_urls(urls)

    async def _open_urls(self, urls: list[dict]):
        """Open URLs in LinkedIn session browser."""
        import subprocess
        import time
        import glob as gb

        user_data_dir = str(Path(__file__).parent.parent.parent / "browser_profile" / "linkedin_chrome")

        # Find Chrome
        chrome_paths = [
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        ]
        chrome_path = None
        for p in chrome_paths:
            if Path(p).exists():
                chrome_path = p
                break

        if not chrome_path:
            print("Chrome not found!")
            return

        # Close existing Chrome instances with this profile
        print("Opening Chrome...")

        urls_to_open = [item['url'] for item in urls]

        # Launch Chrome with multiple URLs
        chrome_cmd = [
            chrome_path,
            f'--user-data-dir={user_data_dir}',
            '--no-first-run',
            '--no-default-browser-check',
        ] + urls_to_open

        subprocess.Popen(chrome_cmd)
        print(f"\n✓ Opened {len(urls)} job search tabs in Chrome!")
        print("Close Chrome when done viewing jobs.")

        # Wait for process to finish
        await asyncio.sleep(600)  # 10 min timeout


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent.parent))
    from app.utils.resume_parser import parse_resume

    if len(sys.argv) < 2:
        print("Usage: python linkedin_scraper.py <resume.pdf>")
        sys.exit(1)

    print("Parsing resume...")
    parsed = parse_resume(sys.argv[1])
    print(f"✓ Parsed: {parsed.get('name', 'Unknown')}")

    scraper = LinkedInJobScraper()
    asyncio.run(scraper.open_linkedin_jobs(parsed))
