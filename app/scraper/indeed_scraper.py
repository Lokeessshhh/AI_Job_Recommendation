"""
Indeed Job Scraper - Opens search and applies filters via Playwright
Auto-matches resume to filter options
"""

import asyncio
import subprocess
import json
from pathlib import Path
from groq import Groq

class IndeedJobScraper:
    """Opens Indeed, enters search, applies filters based on resume."""

    INDEED_URL = "https://in.indeed.com/"

    JOB_TYPE_OPTIONS = {
        "Full-time": "CF3CP",
        "Permanent": "5QWDV",
        "Contractual / Temporary": "T9BXE",
        "Internship": "VDTG7",
        "Part-time": "75GKK",
        "Fresher": "7EQCZ",
        "Freelance": "ZG59D",
        "Volunteer": "UXQZ8",
        "Student job": "4BQ7N",
    }

    EDUCATION_OPTIONS = {
        "Bachelor's degree": "EXSNN",
        "Master's degree": "6QC5F",
        "Doctoral degree": "HFDVW",
        "Diploma": "UTPWG",
        "10th Pass": "",
        "12th Pass": "",
    }

    def __init__(self, api_key: str = None):
        import os
        self.user_data_dir = str(Path(__file__).parent.parent.parent / "browser_profile" / "indeed_chrome")
        self.api_key = api_key or os.getenv("GROQ_API_KEY", "")
        if not self.api_key:
            raise ValueError("GROQ_API_KEY not set. Please configure it in .env")

    def ask_date_posted(self) -> str:
        """Ask user to select date posted filter."""
        print("\n=== DATE POSTED ===")
        print("1. Last 24 hours")
        print("2. Last 3 days")
        print("3. Last 7 days")
        print("4. Last 14 days")

        choice = input("\nSelect (1, 2, 3, or 4): ").strip()

        date_map = {
            "1": "Last 24 hours",
            "2": "Last 3 days",
            "3": "Last 7 days",
            "4": "Last 14 days",
        }

        return date_map.get(choice, "Last 24 hours")

    def ask_location(self, resume_location: str) -> str:
        """Ask user to select location."""
        print(f"\n=== LOCATION ===")
        print(f"Resume location: {resume_location}")
        print("1. Use resume location")
        print("2. All India")

        choice = input("\nSelect (1 or 2): ").strip()

        if choice == "2":
            return "India"
        else:
            return resume_location

    async def match_job_types_from_resume(self, parsed_resume: dict) -> list[str]:
        """Auto-match resume to Indeed job types using AI."""
        client = Groq(api_key=self.api_key)

        prompt = f"""Based on this resume, select applicable job types from these options:
        Full-time, Permanent, Contractual / Temporary, Internship, Part-time, Fresher, Freelance, Volunteer, Student job

        Resume:
        - Role: {parsed_resume.get('role', '')}
        - Experience: {parsed_resume.get('experience', 'fresher')}
        - Work: {json.dumps(parsed_resume.get('work_experience', []))}

        Return ONLY comma-separated job types, nothing else.
        If fresher/intern, include "Fresher" or "Internship"."""

        response = client.chat.completions.create(
            model="llama-3.1-8b-instant",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
            max_completion_tokens=100,
            stream=False
        )

        selected = response.choices[0].message.content.strip()
        
        # Match against valid options
        valid = []
        for opt in self.JOB_TYPE_OPTIONS.keys():
            if opt.lower() in selected.lower():
                valid.append(opt)

        return valid if valid else ["Fresher", "Internship", "Full-time"]

    async def match_education_from_resume(self, parsed_resume: dict) -> list[str]:
        """Auto-match resume to Indeed education levels using AI."""
        client = Groq(api_key=self.api_key)

        prompt = f"""Based on this resume education, select ONLY the HIGHEST education level completed from these options:
Bachelor's degree, Master's degree, Doctoral degree, Diploma, 10th Pass, 12th Pass

Resume education:
{json.dumps(parsed_resume.get('education', []))}

RULES:
- If Bachelor's degree/B.E/B.Tech - select ONLY "Bachelor's degree"
- If Master's degree/M.Tech/M.E/MCA - select ONLY "Master's degree"
- If PhD - select ONLY "Doctoral degree"
- Return ONLY ONE option, nothing else."""

        response = client.chat.completions.create(
            model="llama-3.1-8b-instant",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
            max_completion_tokens=50,
            stream=False
        )

        selected = response.choices[0].message.content.strip()

        # Match against valid options
        valid = []
        for opt in self.EDUCATION_OPTIONS.keys():
            if opt.lower() in selected.lower():
                valid.append(opt)

        # If multiple selected, take only the highest
        if len(valid) > 1:
            priority = ["Doctoral degree", "Master's degree", "Bachelor's degree", "Diploma"]
            for p in priority:
                if p in valid:
                    return [p]

        return valid if valid else ["Bachelor's degree"]

    async def search_indeed_jobs(self, queries: list[dict], parsed_resume: dict):
        """Open Indeed, enter search, auto-apply filters."""
        import os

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

        # Close existing Chrome
        print("Closing existing Chrome...")
        os.system("taskkill /F /IM chrome.exe 2>nul")
        await asyncio.sleep(3)

        # Create user data dir
        Path(self.user_data_dir).mkdir(parents=True, exist_ok=True)

        # Launch Chrome
        cdp_port = 9224
        print("\nOpening Indeed in Chrome...")
        subprocess.Popen([
            chrome_path,
            f'--user-data-dir={self.user_data_dir}',
            f'--remote-debugging-port={cdp_port}',
            '--no-first-run',
            '--no-default-browser-check',
            self.INDEED_URL
        ])

        await asyncio.sleep(5)

        # Connect via Playwright
        from playwright.async_api import async_playwright

        print("Connecting to Chrome...")
        playwright = await async_playwright().start()
        browser = await playwright.chromium.connect_over_cdp(f"http://localhost:{cdp_port}")

        contexts = browser.contexts
        if not contexts:
            print("No browser contexts found")
            await playwright.stop()
            return

        context = contexts[0]
        page = context.pages[0] if context.pages else await context.new_page()

        # Auto-match resume to filters
        print("\nMatching resume to Indeed filters...")
        job_types = await self.match_job_types_from_resume(parsed_resume)
        education_levels = await self.match_education_from_resume(parsed_resume)

        # Ask user for location
        resume_location = parsed_resume.get('location', '')
        location = self.ask_location(resume_location)

        print(f"\n✓ Auto-selected filters:")
        print(f"  Job types: {', '.join(job_types)}")
        print(f"  Education: {', '.join(education_levels)}")
        print(f"  Location: {location}")

        # Ask user for date posted
        date_posted = self.ask_date_posted()

        # Get role from first query
        role = queries[0]['role'] if queries else "AI Engineer"
        print(f"\n✓ Starting search for: {role}")

        # Navigate to Indeed
        await page.goto(self.INDEED_URL, wait_until="domcontentloaded", timeout=60000)
        await asyncio.sleep(2)

        # Step 1: Enter keyword
        print("\nEntering keyword...")
        keyword_input = await page.query_selector("#text-input-what")
        if keyword_input:
            await keyword_input.fill("")
            await keyword_input.type(role, delay=50)
            await asyncio.sleep(1)

            # Select first dropdown option
            first_option = await page.query_selector("#what-autocomplete-suggestions a")
            if first_option:
                await first_option.click()
                await asyncio.sleep(1)

        # Step 2: Enter location
        print("Entering location...")
        location_input = await page.query_selector("#text-input-where")
        if location_input:
            await location_input.fill("")
            await location_input.type(location, delay=50)
            await asyncio.sleep(1)

            # Select first dropdown option
            first_option = await page.query_selector("#where-autocomplete-suggestions a")
            if first_option:
                await first_option.click()
                await asyncio.sleep(1)

        # Step 3: Click Find jobs
        print("Clicking Find jobs...")
        search_btn = await page.query_selector(".yosegi-InlineWhatWhere-primaryButton")
        if search_btn:
            await search_btn.click()
            await asyncio.sleep(3)

            # Close Job Alert popup if it appears
            print("Checking for Job Alert popup...")
            close_popup_btn = await page.query_selector('#mosaic-desktopserpjapopup button[aria-label="close"]')
            if close_popup_btn:
                print("Closing Job Alert popup...")
                await close_popup_btn.click()
                await asyncio.sleep(2)

        # Step 4: Select radius = 50km
        print("Selecting radius: 50km...")
        radius_btn = await page.query_selector("#filter-radius")
        if radius_btn:
            await radius_btn.click()
            await asyncio.sleep(1)

            radius_50 = await page.query_selector('a[href*="radius=50"]')
            if radius_50:
                await radius_50.click()
                await asyncio.sleep(3)

        # Step 5: Select job types (modal with checkboxes)
        print(f"Selecting job types: {', '.join(job_types)}...")
        jobtype_btn = await page.query_selector("#filter-jobtype1")
        if jobtype_btn:
            await jobtype_btn.click()
            await asyncio.sleep(1)

            # Click checkboxes
            for jt in job_types:
                # Try to find by label text
                checkbox = await page.query_selector(f'label:has-text("{jt}") input[type="checkbox"]')
                if not checkbox:
                    checkbox = await page.query_selector(f'input[type="checkbox"][aria-label="{jt}"]')
                if not checkbox:
                    checkbox = await page.query_selector(f'label:has-text("{jt}")')
                if checkbox:
                    await checkbox.click()
                    await asyncio.sleep(0.5)

            # Click Update button
            update_btn = await page.query_selector('button[type="submit"][form="filter-jobtype1-menu"]')
            if update_btn:
                await update_btn.click()
                await asyncio.sleep(3)

        # Step 6: Select education levels (modal with checkboxes)
        print(f"Selecting education levels: {', '.join(education_levels)}...")
        edu_btn = await page.query_selector("#filter-taxo1")
        if edu_btn:
            await edu_btn.click()
            await asyncio.sleep(1)

            # Click checkboxes
            for edu in education_levels:
                # Try to find by label text
                checkbox = await page.query_selector(f'label:has-text("{edu}") input[type="checkbox"]')
                if not checkbox:
                    checkbox = await page.query_selector(f'input[type="checkbox"][aria-label="{edu}"]')
                if not checkbox:
                    checkbox = await page.query_selector(f'label:has-text("{edu}")')
                if checkbox:
                    await checkbox.click()
                    await asyncio.sleep(0.5)

            # Click Update button
            update_btn = await page.query_selector('button[type="submit"][form="filter-taxo1-menu"]')
            if update_btn:
                await update_btn.click()
                await asyncio.sleep(3)

        # Step 7: Select date posted
        print(f"Selecting date: {date_posted}...")
        date_btn = await page.query_selector("#fromAge_filter_button")
        if date_btn:
            await date_btn.click()
            await asyncio.sleep(1)

            date_link = await page.query_selector(f'a[aria-label="{date_posted}"]')
            if date_link:
                await date_link.click()
                await asyncio.sleep(3)

        print("\n" + "="*60)
        print("✓ INDEED SEARCH COMPLETE")
        print("="*60)
        print("\nBrowser will remain open. Close it manually when done.")

        # Wait indefinitely (keep browser open)
        try:
            while True:
                await asyncio.sleep(60)
        except KeyboardInterrupt:
            print("\nClosing browser...")
            await browser.close()
            await playwright.stop()


async def main():
    """Load user from DB and open Indeed."""
    import sys
    import sqlite3

    sys.path.insert(0, str(Path(__file__).parent.parent.parent))

    db_path = Path(__file__).parent.parent.parent / "data" / "users.db"

    if not db_path.exists():
        print("No users found. Please parse a resume first.")
        print("Run: python app/utils/resume_parser.py <your_resume.pdf>")
        sys.exit(1)

    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.execute("SELECT * FROM users ORDER BY created_at DESC LIMIT 1")
        row = cursor.fetchone()

    if not row:
        print("No users found in database.")
        sys.exit(1)

    user = {
        'name': row['name'],
        'email': row['email'],
        'parsed_resume': json.loads(row['parsed_resume']),
        'search_queries': json.loads(row['search_queries']),
    }

    print(f"\nWelcome {user['name']}!")
    print("Opening Indeed job search...\n")

    scraper = IndeedJobScraper()
    await scraper.search_indeed_jobs(
        user['search_queries'],
        user['parsed_resume']
    )


if __name__ == "__main__":
    import sys
    asyncio.run(main())
