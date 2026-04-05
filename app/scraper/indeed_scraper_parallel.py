"""
Indeed Job Scraper - Parallel scraping with full detail extraction
Accepts CLI args for filters, scrapes all tabs in parallel with detailed job info
"""

import asyncio
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from datetime import datetime
from playwright.async_api import async_playwright, Page

# DB connection for saving jobs
_db_conn = None
_jobs_saved_count = 0

def get_db_connection():
    """Get or create database connection."""
    global _db_conn
    if _db_conn is None:
        try:
            import psycopg2
            _db_conn = psycopg2.connect(
                host='localhost',
                port='5432',
                dbname='jobai_db',
                user='jobai',
                password='865559f19591'
            )
        except Exception as e:
            log(f"DB connection error: {e}")
            _db_conn = False
    return _db_conn if _db_conn else None


def save_job_to_db(job_data):
    """Save a single job to PostgreSQL with all fields as proper columns."""
    global _jobs_saved_count
    try:
        conn = get_db_connection()
        if not conn:
            return False

        cur = conn.cursor()
        description = job_data.get("job_description", "") or job_data.get("company_detail", "")

        # Normalize workplace type
        workplace = job_data.get("workplace_type", "") or ""
        if not workplace:
            wt_list = job_data.get("workplace_types", [])
            if wt_list:
                workplace = wt_list[0].split("\n")[0].strip()

        # Normalize job type
        job_type = job_data.get("job_type", "") or ""
        if not job_type:
            wt_list = job_data.get("workplace_types", [])
            for wt in wt_list:
                wt_str = wt.split("\n")[0].strip()
                for jt in ("Full-time", "Part-time", "Contract", "Internship", "Temporary"):
                    if jt.lower() in wt_str.lower():
                        job_type = jt
                        break
                if job_type:
                    break

        cur.execute("""
            INSERT INTO scraped_jobs
            (job_id, source, job_title, company, location, salary, job_url,
             description, has_easy_apply, posted_time, workplace_type, job_type,
             company_logo, applicants, is_promoted, scraped_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (job_id, source) DO NOTHING
        """, (
            str(job_data.get("job_id", "")),
            job_data.get("source", "indeed"),
            job_data.get("job_title", ""),
            job_data.get("company", ""),
            job_data.get("location", ""),
            job_data.get("salary_info", "") or job_data.get("salary", ""),
            job_data.get("job_url", ""),
            description[:50000],
            job_data.get("has_easy_apply", False),
            job_data.get("posted_time", "") or job_data.get("posted_time_detail", ""),
            workplace,
            job_type,
            job_data.get("company_logo", "") or job_data.get("company_logo_detail", ""),
            job_data.get("applicants", ""),
            False,  # Indeed doesn't have promoted flag
            datetime.now()
        ))
        conn.commit()
        cur.close()
        _jobs_saved_count += 1
        if _jobs_saved_count % 5 == 0:
            log(f"[DB] Total jobs saved to database: {_jobs_saved_count}")
        return True
    except Exception as e:
        log(f"[DB ERROR] {e}")
        return False


def log(msg: str):
    """Print with timestamp, Windows-safe ASCII, unbuffered."""
    import datetime
    ts = datetime.datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)


def clean_text(text: str) -> str:
    if not text:
        return ""
    return " ".join(text.split())


async def scrape_job_details_from_panel(page: Page, job_card) -> dict:
    """Scrape detailed job info from the opened details panel."""
    try:
        await asyncio.sleep(0.5)
        details = {}

        # Job title
        title_elem = await page.query_selector("#jobTitleText")
        if not title_elem:
            title_elem = await page.query_selector("h1[data-testid='jobsearch-JobInfoHeader-title']")
        details["job_title_detail"] = clean_text(await title_elem.inner_text()) if title_elem else ""

        # Company
        company_elem = await page.query_selector("[data-testid='inlineHeader-companyName'] a")
        if not company_elem:
            company_elem = await page.query_selector("[data-testid='company-name'] a")
        details["company_detail"] = clean_text(await company_elem.inner_text()) if company_elem else ""

        # Location
        loc_elem = await page.query_selector("[data-testid='jobsearch-JobInfoHeader-subtitle'] div[data-testid='text-location']")
        if not loc_elem:
            loc_elem = await page.query_selector("[data-testid='text-location']")
        details["location_detail"] = clean_text(await loc_elem.inner_text()) if loc_elem else ""

        # Job description
        desc_elem = await page.query_selector("#jobDescriptionText")
        if not desc_elem:
            desc_elem = await page.query_selector("[data-testid='jobDescriptionText']")
        details["job_description"] = clean_text(await desc_elem.inner_text()) if desc_elem else ""

        # Posted time
        posted_elem = await page.query_selector("[data-testid='jobsearch-JobInfoHeader-subtitle'] span")
        details["posted_time_detail"] = clean_text(await posted_elem.inner_text()) if posted_elem else ""

        # Easy Apply
        easy_apply = await page.query_selector("button[data-testid='indeedApplyApplyButton']")
        details["has_easy_apply_detail"] = easy_apply is not None

        # Salary
        salary_elem = await page.query_selector("[id='SALARY']")
        if not salary_elem:
            salary_elem = await page.query_selector("div[data-testid='attribute_snippet_testid']")
        details["salary_info"] = clean_text(await salary_elem.inner_text()) if salary_elem else ""

        # Full job URL
        full_url_elem = await page.query_selector("#jobTitle a")
        if full_url_elem:
            details["full_job_url"] = await full_url_elem.get_attribute("href")

        return details

    except Exception as e:
        return {}


async def scrape_jobs_for_query(
    page: Page,
    url: str,
    role: str,
    max_pages: int = 1
) -> list[dict]:
    """Scrape jobs for a single Indeed search query with detail extraction."""
    jobs_data = []
    total_scraped = 0
    seen_jobs = set()

    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=60000)
        await asyncio.sleep(3)

        for current_page in range(1, max_pages + 1):
            await asyncio.sleep(1)

            # Smart scroll to load jobs
            scroll_attempts = 0
            no_new_jobs_count = 0

            while scroll_attempts < 20:
                job_list = await page.query_selector("#mosaic-provider-jobcards")
                if not job_list:
                    job_list = await page.query_selector("ul[role='list']")
                
                if job_list:
                    await page.mouse.move(300, 400)
                    await page.mouse.wheel(0, 300)
                else:
                    await page.mouse.move(300, 400)
                    await page.mouse.wheel(0, 300)
                
                await asyncio.sleep(0.8)
                
                # Try multiple selectors for job cards
                job_cards_temp = await page.query_selector_all("div.job_seen_beacon")
                if not job_cards_temp:
                    job_cards_temp = await page.query_selector_all("td.resultContent")
                if not job_cards_temp:
                    job_cards_temp = await page.query_selector_all("div.card-content")
                
                current_count = len(job_cards_temp)

                if current_count == 0 or current_count == len(jobs_data):
                    no_new_jobs_count += 1
                    if no_new_jobs_count >= 3:
                        break
                else:
                    no_new_jobs_count = 0

                scroll_attempts += 1

            # Get job cards with fallback selectors
            job_cards = await page.query_selector_all("div.job_seen_beacon")
            if not job_cards:
                job_cards = await page.query_selector_all("td.resultContent")
            if not job_cards:
                job_cards = await page.query_selector_all("div.jobsearch-ResultsCard")

            log(f"[{role}] Found {len(job_cards)} job cards")

            for job_card in job_cards:
                try:
                    await job_card.scroll_into_view_if_needed()
                    await asyncio.sleep(0.1)

                    # Try multiple selectors for job link
                    job_link = await job_card.query_selector("h2.jobTitle a.jcs-JobTitle")
                    if not job_link:
                        job_link = await job_card.query_selector("h2.jobTitle a")
                    if not job_link:
                        job_link = await job_card.query_selector("a[data-jk]")
                    if not job_link:
                        continue

                    job_id = await job_link.get_attribute("data-jk")
                    if not job_id:
                        continue

                    # Skip duplicates (use role+job_id to avoid cross-role dedup)
                    unique_key = f"{role}_{job_id}"
                    if unique_key in seen_jobs:
                        continue
                    seen_jobs.add(unique_key)

                    # Get basic info
                    title_elem = await job_link.query_selector("span")
                    job_title = clean_text(await title_elem.inner_text()) if title_elem else "Unknown"

                    company_elem = await job_card.query_selector("span[data-testid='company-name']")
                    if not company_elem:
                        company_elem = await job_card.query_selector("span.companyName")
                    company = clean_text(await company_elem.inner_text()) if company_elem else "Unknown"

                    location_elem = await job_card.query_selector("div[data-testid='text-location']")
                    if not location_elem:
                        location_elem = await job_card.query_selector("div.companyLocation")
                    location = clean_text(await location_elem.inner_text()) if location_elem else ""

                    # Posted time
                    time_elem = await job_card.query_selector("span[data-testid='myJobsStateDate']")
                    if not time_elem:
                        time_elem = await job_card.query_selector("span.date")
                    posted_time = clean_text(await time_elem.inner_text()) if time_elem else ""

                    # Easy Apply
                    apply_elem = await job_card.query_selector("span[data-testid='indeedApply']")
                    if not apply_elem:
                        apply_elem = await job_card.query_selector("button[data-testid='indeedApply']")
                    has_easy_apply = apply_elem is not None

                    # Salary
                    salary_elem = await job_card.query_selector("div.salary-snippet-container")
                    if not salary_elem:
                        salary_elem = await job_card.query_selector("span.salaryText")
                    salary = clean_text(await salary_elem.inner_text()) if salary_elem else ""

                    job_url = await job_link.get_attribute("href")
                    if job_url and not job_url.startswith("http"):
                        job_url = "https://in.indeed.com" + job_url

                    job_data = {
                        "job_id": job_id,
                        "job_title": job_title,
                        "company": company,
                        "location": location,
                        "posted_time": posted_time,
                        "salary": salary,
                        "job_url": job_url,
                        "has_easy_apply": has_easy_apply,
                        "source": "indeed",
                        "query_role": role,
                        "page": current_page,
                        "scraped_at": datetime.now().isoformat(),
                    }

                    # CLICK to open details and extract full info
                    await job_card.scroll_into_view_if_needed()
                    await asyncio.sleep(0.3)
                    await job_link.click(force=True)
                    await asyncio.sleep(0.8)
                    
                    details = await scrape_job_details_from_panel(page, job_card)
                    if details:
                        job_data.update(details)

                    # SAVE TO DB IMMEDIATELY
                    if save_job_to_db(job_data):
                        log(f"[{role}] {total_scraped + 1} jobs scraped: {job_title} at {company} [SAVED]")
                    else:
                        log(f"[{role}] {total_scraped + 1} jobs scraped: {job_title} at {company} [DB FAIL]")

                    jobs_data.append(job_data)
                    total_scraped += 1

                except Exception as e:
                    continue

            # Next page
            if current_page < max_pages:
                next_btn = await page.query_selector("a[data-testid='pagination-page-next']")
                if not next_btn:
                    next_btn = await page.query_selector("button[aria-label*='Next']")
                if next_btn:
                    await next_btn.click()
                    await asyncio.sleep(2)
                else:
                    break

        return jobs_data

    except Exception as e:
        log(f"[{role}] Error: {e}")
        return []


async def scrape_indeed_parallel(
    queries: list[dict],
    time_period: str = "1",
    location: str = "Mumbai%2C+Maharashtra",
    radius: str = "50",
    max_pages: int = 1
) -> int:
    """Scrape all queries in parallel using Chrome with same session."""

    # Build URLs
    fromage_map = {"1": "1", "3": "3", "7": "7", "14": "14"}
    fromage = fromage_map.get(time_period, "1")

    urls = []
    for q in queries[:3]:
        role = q.get("role", q.get("query", "")).replace(" ", "+")
        url = f"https://in.indeed.com/jobs?q={role}&l={location}&fromage={fromage}&radius={radius}"
        urls.append({"url": url, "role": q.get("role", q.get("query", ""))})

    roles_list = [u["role"] for u in urls]
    log(f"Starting Indeed scraper for {len(urls)} roles: {', '.join(roles_list)}")

    user_data_dir = str(Path(__file__).parent.parent.parent / "browser_profile" / "indeed_chrome")
    Path(user_data_dir).mkdir(parents=True, exist_ok=True)

    # Check if session exists
    session_file = Path(__file__).parent.parent.parent / "data" / "indeed_session.json"
    if not session_file.exists() and not Path(user_data_dir).exists():
        log("No Indeed session found. Please authenticate first.")
        return 0

    # Close ONLY Indeed-related Chrome instances, not ALL Chrome
    log("Closing existing Indeed Chrome...")
    os.system("taskkill /F /FI \"WINDOWTITLE eq Indeed*\" 2>nul")
    await asyncio.sleep(2)

    chrome_paths = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    chrome_path = next((p for p in chrome_paths if Path(p).exists()), None)
    if not chrome_path:
        log("Chrome not found!")
        return 0

    # Launch ONE Chrome with saved session and all URLs as tabs
    cdp_port = 9225
    urls_to_open = [u["url"] for u in urls]
    log(f"Launching Chrome with saved session ({len(urls_to_open)} tabs)...")
    
    proc = subprocess.Popen([
        chrome_path,
        f"--user-data-dir={user_data_dir}",
        f"--remote-debugging-port={cdp_port}",
        "--no-first-run",
        "--no-default-browser-check",
        "--new-window"
    ] + urls_to_open, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    
    await asyncio.sleep(6)

    all_jobs = []
    
    try:
        async with async_playwright() as p:
            browser = await p.chromium.connect_over_cdp(f"http://localhost:{cdp_port}")
            context = browser.contexts[0]
            pages = context.pages
            
            log(f"Connected to Chrome with {len(pages)} tabs")
            
            for i, u in enumerate(urls[:3]):
                if i < len(pages):
                    page = pages[i]
                    await page.goto(u["url"], wait_until="domcontentloaded", timeout=60000)
                    await asyncio.sleep(2)
                    log(f"[{u['role']}] Tab {i+1} ready")

            # Scrape all tabs in parallel
            tasks = []
            for i, u in enumerate(urls[:3]):
                if i < len(pages):
                    page = pages[i]
                    tasks.append(scrape_jobs_for_query(page, u["url"], u["role"], max_pages))
                else:
                    new_page = await context.new_page()
                    await new_page.goto(u["url"], wait_until="domcontentloaded", timeout=60000)
                    await asyncio.sleep(2)
                    tasks.append(scrape_jobs_for_query(new_page, u["url"], u["role"], max_pages))

            results = await asyncio.gather(*tasks, return_exceptions=True)

            for result in results:
                if isinstance(result, list):
                    all_jobs.extend(result)

            await browser.close()
            
    except Exception as e:
        log(f"Scraping error: {e}")
    
    # Close Chrome completely
    proc.terminate()
    await asyncio.sleep(1)

    log(f"=" * 50)
    log(f"TOTAL: {len(all_jobs)} jobs scraped")
    log(f"TOTAL: {_jobs_saved_count} jobs saved to database")

    # Print summary per role
    role_counts = {}
    for job in all_jobs:
        role = job.get("query_role", "unknown")
        role_counts[role] = role_counts.get(role, 0) + 1

    for role, count in role_counts.items():
        log(f"{role}: {count} jobs")
    log(f"=" * 50)

    return len(all_jobs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Indeed Job Scraper (Parallel)")
    parser.add_argument("--queries", type=str, required=True, help="JSON string of queries")
    parser.add_argument("--time-period", type=str, default="1")
    parser.add_argument("--location", type=str, default="Mumbai%2C+Maharashtra")
    parser.add_argument("--radius", type=str, default="50")
    parser.add_argument("--max-pages", type=int, default=1)

    args = parser.parse_args()
    queries = json.loads(args.queries)

    count = asyncio.run(scrape_indeed_parallel(
        queries=queries,
        time_period=args.time_period,
        location=args.location,
        radius=args.radius,
        max_pages=args.max_pages
    ))
    log(f"Finished scraping {count} jobs from Indeed")
