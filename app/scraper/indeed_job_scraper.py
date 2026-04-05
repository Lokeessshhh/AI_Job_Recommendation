"""
Indeed Job Scraper - Complete flow: search + filters + scraping
"""

import asyncio
import json
import os
import subprocess
import sqlite3
from pathlib import Path
from datetime import datetime
from playwright.async_api import async_playwright, Page
from groq import Groq


def clean_text(text: str) -> str:
    """Clean whitespace and newlines from text."""
    if not text:
        return ""
    return " ".join(text.split())


class IndeedJobScraper:
    """Opens Indeed, enters search, applies filters, and scrapes jobs."""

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
    }

    def __init__(self, api_key: str = None):
        import os
        self.user_data_dir = str(Path(__file__).parent.parent.parent / "browser_profile" / "indeed_chrome")
        self.api_key = api_key or os.getenv("GROQ_API_KEY", "")
        if not self.api_key:
            raise ValueError("GROQ_API_KEY not set. Please configure it in .env")

    def ask_date_posted(self) -> str:
        print("\n=== DATE POSTED ===")
        print("1. Last 24 hours")
        print("2. Last 3 days")
        print("3. Last 7 days")
        print("4. Last 14 days")
        choice = input("\nSelect (1, 2, 3, or 4): ").strip()
        date_map = {"1": "Last 24 hours", "2": "Last 3 days", "3": "Last 7 days", "4": "Last 14 days"}
        return date_map.get(choice, "Last 24 hours")

    def ask_location(self, resume_location: str) -> str:
        print(f"\n=== LOCATION ===")
        print(f"Resume location: {resume_location}")
        print("1. Use resume location")
        print("2. All India")
        choice = input("\nSelect (1 or 2): ").strip()
        return "India" if choice == "2" else resume_location

    async def match_job_types_from_resume(self, parsed_resume: dict) -> list[str]:
        client = Groq(api_key=self.api_key)
        prompt = f"""Based on this resume, select applicable job types from these options:
        Full-time, Permanent, Contractual / Temporary, Internship, Part-time, Fresher, Freelance, Volunteer, Student job

        Resume:
        - Role: {parsed_resume.get('role', '')}
        - Experience: {parsed_resume.get('experience', 'fresher')}
        - Work: {json.dumps(parsed_resume.get('work_experience', []))}

        Return ONLY comma-separated job types, nothing else."""

        response = client.chat.completions.create(
            model="llama-3.1-8b-instant",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
            max_completion_tokens=100,
            stream=False
        )

        selected = response.choices[0].message.content.strip()
        valid = [opt for opt in self.JOB_TYPE_OPTIONS.keys() if opt.lower() in selected.lower()]
        return valid if valid else ["Fresher", "Internship", "Full-time"]

    async def match_education_from_resume(self, parsed_resume: dict) -> list[str]:
        client = Groq(api_key=self.api_key)
        prompt = f"""Based on this resume education, select ONLY the HIGHEST education level completed from these options:
Bachelor's degree, Master's degree, Doctoral degree, Diploma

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
        valid = [opt for opt in self.EDUCATION_OPTIONS.keys() if opt.lower() in selected.lower()]

        if len(valid) > 1:
            priority = ["Doctoral degree", "Master's degree", "Bachelor's degree", "Diploma"]
            for p in priority:
                if p in valid:
                    return [p]

        return valid if valid else ["Bachelor's degree"]

    async def search_and_scrape(self, queries: list[dict], parsed_resume: dict, max_pages: int = 1, output_dir: str = None):
        """Complete flow: search + filters + scraping."""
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
            return []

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
        print("Connecting to Chrome...")
        playwright = await async_playwright().start()
        browser = await playwright.chromium.connect_over_cdp(f"http://localhost:{cdp_port}")

        contexts = browser.contexts
        if not contexts:
            print("No browser contexts found")
            await playwright.stop()
            return []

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

        # Step 5: Select job types
        if job_types:
            print(f"Selecting job types: {', '.join(job_types)}...")
            jobtype_btn = await page.query_selector("#filter-jobtype1")
            if jobtype_btn:
                await jobtype_btn.click()
                await asyncio.sleep(1)

                for jt in job_types:
                    checkbox = await page.query_selector(f'label:has-text("{jt}") input[type="checkbox"]')
                    if not checkbox:
                        checkbox = await page.query_selector(f'label:has-text("{jt}")')
                    if checkbox:
                        await checkbox.click()
                        await asyncio.sleep(0.5)

                update_btn = await page.query_selector('button[type="submit"][form="filter-jobtype1-menu"]')
                if update_btn:
                    await update_btn.click()
                    await asyncio.sleep(3)

        # Step 6: Select education levels
        if education_levels:
            print(f"Selecting education levels: {', '.join(education_levels)}...")
            edu_btn = await page.query_selector("#filter-taxo1")
            if edu_btn:
                await edu_btn.click()
                await asyncio.sleep(1)

                for edu in education_levels:
                    checkbox = await page.query_selector(f'label:has-text("{edu}") input[type="checkbox"]')
                    if not checkbox:
                        checkbox = await page.query_selector(f'label:has-text("{edu}")')
                    if checkbox:
                        await checkbox.click()
                        await asyncio.sleep(0.5)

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
        print("✓ SEARCH FILTERS APPLIED")
        print("="*60)
        print("\nStarting job scraping...")

        # NOW SCRAPE JOBS
        jobs_data = []
        current_page = 1

        while current_page <= max_pages:
            print(f"\n   Scraping page {current_page}...")
            await asyncio.sleep(2)

            # Scroll to load all job cards
            print("   Scrolling to load job cards...")
            last_job_count = 0
            scroll_attempts = 0
            max_scroll_attempts = 20
            no_new_jobs_count = 0

            while scroll_attempts < max_scroll_attempts:
                job_list = await page.query_selector("ul.css-pygyny")
                if job_list:
                    box = await job_list.bounding_box()
                    if box:
                        mouse_x = box["x"] + box["width"] / 2
                        mouse_y = box["y"] + 100
                        await page.mouse.move(mouse_x, mouse_y)
                        await page.mouse.wheel(0, 300)
                    else:
                        await page.mouse.move(300, 400)
                        await page.mouse.wheel(0, 300)
                else:
                    await page.mouse.move(300, 400)
                    await page.mouse.wheel(0, 300)

                await asyncio.sleep(1.2)
                
                current_cards = await page.query_selector_all("li.css-1ac2h1w div.job_seen_beacon")
                current_count = len(current_cards)

                if current_count == last_job_count:
                    no_new_jobs_count += 1
                    if no_new_jobs_count >= 5:
                        break
                else:
                    no_new_jobs_count = 0

                last_job_count = current_count
                scroll_attempts += 1

            print(f"   Found {last_job_count} job cards")

            if last_job_count == 0:
                print("   No job cards found!")
                break

            # Get all job cards
            job_cards = await page.query_selector_all("li.css-1ac2h1w div.job_seen_beacon")

            jobs_on_page = 0
            for job_card in job_cards:
                try:
                    await job_card.scroll_into_view_if_needed()
                    await asyncio.sleep(0.3)

                    # Get job link
                    job_link = await job_card.query_selector("h2.jobTitle a.jcs-JobTitle")
                    if not job_link:
                        continue

                    # Get job ID
                    job_id = await job_link.get_attribute("data-jk")
                    if not job_id:
                        continue

                    # Skip duplicates
                    if any(j["job_id"] == job_id for j in jobs_data):
                        continue

                    # Get basic info
                    title_elem = await job_link.query_selector("span")
                    job_title = clean_text(await title_elem.inner_text()) if title_elem else "Unknown"

                    company_elem = await job_card.query_selector("span[data-testid='company-name']")
                    company = clean_text(await company_elem.inner_text()) if company_elem else "Unknown"

                    location_elem = await job_card.query_selector("div[data-testid='text-location']")
                    location = clean_text(await location_elem.inner_text()) if location_elem else ""

                    salary_elem = await job_card.query_selector("div.salary-snippet-container span.css-zydy3i")
                    salary = clean_text(await salary_elem.inner_text()) if salary_elem else ""

                    job_href = await job_link.get_attribute("href")
                    job_url = ""
                    if job_href:
                        job_url = "https://in.indeed.com" + job_href if not job_href.startswith("http") else job_href

                    apply_elem = await job_card.query_selector("span[data-testid='indeedApply']")
                    has_easy_apply = apply_elem is not None

                    print(f"   [{jobs_on_page + 1}] {job_title} at {company}")
                    print(f"      ID: {job_id}, Location: {location}, Easy Apply: {has_easy_apply}")

                    job_data = {
                        "job_id": job_id,
                        "job_title": job_title,
                        "company": company,
                        "location": location,
                        "salary": salary,
                        "job_url": job_url,
                        "has_easy_apply": has_easy_apply,
                        "page": current_page,
                        "scraped_at": datetime.now().isoformat(),
                    }

                    # Click to open details panel
                    if job_link:
                        print("      Opening details...")
                        await job_link.click()
                        await asyncio.sleep(2)
                        
                        details = await self._scrape_job_details(page)
                        if details:
                            job_data.update(details)

                    jobs_data.append(job_data)
                    jobs_on_page += 1

                except Exception as e:
                    print(f"      Error scraping job: {e}")
                    continue

            print(f"\n   ✓ Scraped {jobs_on_page} jobs on page {current_page}")

            # Navigate to next page
            if current_page < max_pages:
                print(f"\n   Moving to page {current_page + 1}...")
                next_btn = await page.query_selector("a[data-testid='pagination-page-next']")
                if not next_btn:
                    next_btn = await page.query_selector("a[aria-label='Next Page']")
                
                if next_btn:
                    await next_btn.click()
                    await asyncio.sleep(3)
                else:
                    print("   No next page button found.")
                    break

            current_page += 1

        # Save results
        if output_dir:
            OUTPUT_DIR = Path(output_dir)
            OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

            output_file = OUTPUT_DIR / f"indeed_jobs_{timestamp}.json"
            with open(output_file, "w", encoding="utf-8") as f:
                json.dump(jobs_data, f, indent=2, ensure_ascii=False)
            print(f"\n✓ Saved {len(jobs_data)} jobs to {output_file}")

        # Summary
        print("\n" + "="*60)
        print("SCRAPING COMPLETE")
        print("="*60)
        print(f"Total jobs scraped: {len(jobs_data)}")
        
        easy_apply_count = sum(1 for j in jobs_data if j.get("has_easy_apply"))
        print(f"Easy Apply jobs: {easy_apply_count}")
        print(f"\nSaved in: {output_dir}")

        print("\nClosing browser...")
        await browser.close()
        await playwright.stop()

        return jobs_data

    async def _scrape_job_details(self, page: Page) -> dict:
        """Scrape job details from the opened details panel on the right side."""
        try:
            await asyncio.sleep(1.5)
            details = {}

            # Job title
            title_elem = await page.query_selector("#jobsearch-JobInfoHeader-title span")
            details["job_title_detail"] = clean_text(await title_elem.inner_text()) if title_elem else ""

            # Company
            company_elem = await page.query_selector("span[data-testid='company-name']")
            details["company_detail"] = clean_text(await company_elem.inner_text()) if company_elem else ""

            # Location
            location_elem = await page.query_selector("div[data-testid='text-location']")
            details["location_detail"] = clean_text(await location_elem.inner_text()) if location_elem else ""

            # Salary/Pay
            pay_elem = await page.query_selector("div[aria-label='Pay'] span.js-match-insights-provider-18uwqyc")
            if not pay_elem:
                pay_elem = await page.query_selector("#salaryInfoAndJobType span")
            details["salary_info"] = clean_text(await pay_elem.inner_text()) if pay_elem else ""

            # Job type
            job_type_elem = await page.query_selector("div[aria-label='Job type'] span.js-match-insights-provider-18uwqyc")
            details["job_type_detail"] = clean_text(await job_type_elem.inner_text()) if job_type_elem else ""

            # Schedule
            schedule_elem = await page.query_selector("div[aria-label='Shift and schedule'] span.js-match-insights-provider-18uwqyc")
            details["schedule_info"] = clean_text(await schedule_elem.inner_text()) if schedule_elem else ""

            # Full job description
            desc_elem = await page.query_selector("#jobDescriptionText")
            details["job_description"] = clean_text(await desc_elem.inner_text()) if desc_elem else ""

            # Indeed Apply button
            apply_btn = await page.query_selector("#indeedApplyButton")
            details["has_easy_apply_panel"] = apply_btn is not None

            return details
        except Exception as e:
            print(f"      Error scraping details: {e}")
            return {}


async def main():
    """Load user from DB and run Indeed search + scrape."""
    import sys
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
    print("Starting Indeed search and scraping...\n")

    scraper = IndeedJobScraper()
    
    output_dir = Path(__file__).parent.parent.parent / "data" / "scraped_jobs"
    output_dir.mkdir(parents=True, exist_ok=True)

    await scraper.search_and_scrape(
        user['search_queries'],
        user['parsed_resume'],
        max_pages=1,
        output_dir=str(output_dir)
    )


if __name__ == "__main__":
    asyncio.run(main())
