"""
LinkedIn Job Scraper - Parallel scraping for multiple roles with full detail extraction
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
_stats = {"found": 0, "new": 0, "duplicates": 0, "db_saved": 0, "db_failures": 0}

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
            _db_conn = False  # Mark as failed
    return _db_conn if _db_conn else None


def save_job_to_db(job_data):
    """Save a single job to PostgreSQL with all fields as proper columns."""
    global _jobs_saved_count
    try:
        conn = get_db_connection()
        if not conn:
            _stats["db_failures"] += 1
            return False

        cur = conn.cursor()
        description = job_data.get("job_description", "") or job_data.get("about_company", "")

        # Normalize workplace type
        workplace = job_data.get("workplace_type", "") or ""
        workplace_lower = workplace.lower()
        if not workplace:
            # Try to extract from workplace_types list
            wt_list = job_data.get("workplace_types", [])
            if wt_list:
                workplace = wt_list[0].split("\n")[0].strip()

        # Normalize job type
        job_type = job_data.get("job_type", "") or ""
        if not job_type and workplace:
            # Try to extract from workplace_types like "On-site · Full-time"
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
             company_logo, applicants, is_promoted, hiring_team, scraped_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (job_id, source) DO NOTHING
        """, (
            str(job_data.get("job_id", "")),
            job_data.get("source", "linkedin"),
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
            job_data.get("is_promoted", False),
            json.dumps(job_data.get("hiring_team", []), ensure_ascii=False, default=str) if job_data.get("hiring_team") else None,
            datetime.now()
        ))
        conn.commit()
        cur.close()
        _jobs_saved_count += 1
        _stats["db_saved"] += 1
        if _jobs_saved_count % 5 == 0:
            log(f"[DB] Total jobs saved to database: {_jobs_saved_count}")
        return True
    except Exception as e:
        log(f"[DB ERROR] {e}")
        _stats["db_failures"] += 1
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


async def scrape_job_details_from_panel(page: Page) -> dict:
    """Scrape detailed job info from the opened details panel."""
    try:
        await asyncio.sleep(0.5)
        details = {}

        # Job title
        title_elem = await page.query_selector(".job-details-jobs-unified-top-card__job-title h1 a")
        if not title_elem:
            title_elem = await page.query_selector(".job-details-jobs-unified-top-card__job-title h1")
        details["job_title_detail"] = clean_text(await title_elem.inner_text()) if title_elem else ""

        # Company
        company_elem = await page.query_selector(".job-details-jobs-unified-top-card__company-name a")
        details["company_detail"] = clean_text(await company_elem.inner_text()) if company_elem else ""

        # Company logo
        logo_elem = await page.query_selector(".job-details-jobs-unified-top-card__container--two-pane img.ivm-view-attr__img--centered")
        details["company_logo_detail"] = await logo_elem.get_attribute("src") if logo_elem else ""

        # Location, posted time, applicants
        meta_elem = await page.query_selector(".job-details-jobs-unified-top-card__tertiary-description-container")
        if meta_elem:
            meta_text = await meta_elem.inner_text()
            parts = meta_text.split("·")
            for i, part in enumerate(parts):
                part = part.strip()
                if i == 0:
                    details["location_detail"] = part
                elif "ago" in part.lower() or "hour" in part.lower() or "day" in part.lower() or "week" in part.lower():
                    details["posted_time_detail"] = part
                elif "applicant" in part.lower():
                    details["applicants"] = part

        # Workplace type (extract workplace + job type from fit buttons)
        fit_buttons = await page.query_selector_all(".job-details-fit-level-preferences button")
        workplace_types = []
        workplace_type = ""
        job_type = ""
        for btn in fit_buttons:
            btn_text = (await btn.inner_text()).strip()
            if btn_text:
                workplace_types.append(btn_text)
                bt = btn_text.lower()
                if not workplace_type and any(w in bt for w in ("on-site", "remote", "hybrid")):
                    workplace_type = btn_text
                if not job_type and any(t in bt for t in ("full-time", "part-time", "contract", "internship", "temporary")):
                    job_type = btn_text
        details["workplace_types"] = workplace_types
        details["workplace_type"] = workplace_type
        details["job_type"] = job_type

        # Easy Apply
        easy_apply_btn = await page.query_selector("button[data-job-id][aria-label*='Easy Apply']")
        details["has_easy_apply_detail"] = easy_apply_btn is not None

        # Job description
        desc_elem = await page.query_selector("#job-details")
        if not desc_elem:
            desc_elem = await page.query_selector(".jobs-description__content")
        details["job_description"] = clean_text(await desc_elem.inner_text()) if desc_elem else ""

        # About company
        company_desc_elem = await page.query_selector(".jobs-company__company-description")
        details["about_company"] = clean_text(await company_desc_elem.inner_text()) if company_desc_elem else ""

        # Hiring team
        hiring_team = []
        hiring_elems = await page.query_selector_all(
            ".job-details-people-who-can-help__section--two-pane .hirer-card__hirer-information"
        )
        for hiring_elem in hiring_elems:
            name_elem = await hiring_elem.query_selector(".jobs-poster__name")
            title_elem = await hiring_elem.query_selector(".text-body-small")
            connection_elem = await hiring_elem.query_selector(".hirer-card__connection-degree")
            hiring_team.append(
                {
                    "name": clean_text(await name_elem.inner_text()) if name_elem else "",
                    "title": clean_text(await title_elem.inner_text()) if title_elem else "",
                    "connection": clean_text(await connection_elem.inner_text()) if connection_elem else "",
                }
            )
        details["hiring_team"] = hiring_team

        # Salary
        salary_elem = await page.query_selector("#SALARY")
        if salary_elem:
            salary_text = await salary_elem.inner_text()
            if salary_text.strip():
                details["salary_info"] = clean_text(salary_text)

        return details

    except Exception as e:
        return {}


async def scrape_jobs_for_query(
    page: Page,
    url: str,
    role: str,
    max_pages: int = 1
) -> list[dict]:
    """Scrape jobs for a single search query with full detail extraction."""
    jobs_data = []
    total_scraped = 0

    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=60000)
        await asyncio.sleep(2)

        for current_page in range(1, max_pages + 1):
            await asyncio.sleep(1)

            # Smart scroll to load jobs (up to 20 attempts, stops when no new jobs)
            last_job_count = 0
            scroll_attempts = 0
            max_scroll_attempts = 20
            no_new_jobs_count = 0

            while scroll_attempts < max_scroll_attempts:
                job_list = await page.query_selector("ul.scaffold-layout__list")
                if not job_list:
                    job_list = await page.query_selector("ul.MfXGAIgCsgdAQrmAinvfoMrJPEEsCYmMk")
                
                if job_list:
                    box = await job_list.bounding_box()
                    if box:
                        await page.mouse.move(box["x"] + box["width"] / 2, box["y"] + 100)
                        await page.mouse.wheel(0, 300)
                    else:
                        await page.mouse.move(300, 400)
                        await page.mouse.wheel(0, 300)
                else:
                    await page.mouse.move(300, 400)
                    await page.mouse.wheel(0, 300)
                
                await asyncio.sleep(0.8)
                
                job_cards_temp = await page.query_selector_all("li.scaffold-layout__list-item")
                current_count = len(job_cards_temp)

                if current_count == last_job_count:
                    no_new_jobs_count += 1
                    if no_new_jobs_count >= 3:
                        break
                else:
                    no_new_jobs_count = 0

                last_job_count = current_count
                scroll_attempts += 1

            # Get job cards
            job_cards = await page.query_selector_all("li.scaffold-layout__list-item")
            if not job_cards:
                job_cards = await page.query_selector_all("div[data-job-id]")

            log(f"[{role}] Found {len(job_cards)} job cards")
            _stats["found"] += len(job_cards)

            for job_card in job_cards:
                try:
                    await job_card.scroll_into_view_if_needed()
                    await asyncio.sleep(0.1)

                    # Get job ID
                    job_id_elem = await job_card.query_selector("div[data-job-id]")
                    if job_id_elem:
                        job_id = await job_id_elem.get_attribute("data-job-id")
                    else:
                        job_id = await job_card.get_attribute("data-occludable-job-id")

                    if not job_id:
                        continue

                    # Skip duplicates
                    if any(j["job_id"] == job_id for j in jobs_data):
                        _stats["duplicates"] += 1
                        continue

                    # Get basic info
                    title_elem = await job_card.query_selector(".artdeco-entity-lockup__title a")
                    if not title_elem:
                        continue
                    
                    # Get text from first span only to avoid duplication
                    title_span = await title_elem.query_selector("span")
                    job_title = clean_text(await title_span.inner_text()) if title_span else clean_text(await title_elem.inner_text())

                    company_elem = await job_card.query_selector(".artdeco-entity-lockup__subtitle")
                    company = clean_text(await company_elem.inner_text()) if company_elem else "Unknown"

                    # Skip already applied jobs
                    applied_elem = await job_card.query_selector("li.job-card-container__footer-job-state:has-text('Applied')")
                    if applied_elem:
                        continue

                    location_elem = await job_card.query_selector(".job-card-container__metadata-wrapper li")
                    location = clean_text(await location_elem.inner_text()) if location_elem else ""

                    # Posted time
                    time_elem = await job_card.query_selector("time")
                    posted_time = await time_elem.inner_text() if time_elem else ""

                    # Easy Apply
                    easy_apply_elem = await job_card.query_selector("li:has-text('Easy Apply')")
                    has_easy_apply = easy_apply_elem is not None

                    job_url = await title_elem.get_attribute("href")
                    if job_url and not job_url.startswith("http"):
                        job_url = "https://www.linkedin.com" + job_url

                    # Company logo
                    logo_elem = await job_card.query_selector("img.ivm-view-attr__img--centered")
                    company_logo = await logo_elem.get_attribute("src") if logo_elem else ""

                    # Check for promoted/viewed
                    promoted_elem = await job_card.query_selector("li:has-text('Promoted')")
                    is_promoted = promoted_elem is not None
                    
                    viewed_elem = await job_card.query_selector("li:has-text('Viewed')")
                    is_viewed = viewed_elem is not None

                    job_data = {
                        "job_id": job_id,
                        "job_title": job_title,
                        "company": company,
                        "location": location,
                        "posted_time": posted_time,
                        "job_url": job_url,
                        "company_logo": company_logo,
                        "has_easy_apply": has_easy_apply,
                        "is_promoted": is_promoted,
                        "is_viewed": is_viewed,
                        "source": "linkedin",
                        "query_role": role,
                        "page": current_page,
                        "scraped_at": datetime.now().isoformat(),
                    }

                    # CLICK job card to open details and extract full info
                    await job_card.scroll_into_view_if_needed()
                    await asyncio.sleep(0.3)
                    await title_elem.click(force=True)
                    await asyncio.sleep(0.8)
                    
                    details = await scrape_job_details_from_panel(page)
                    if details:
                        job_data.update(details)

                    # SAVE TO DB IMMEDIATELY
                    if save_job_to_db(job_data):
                        log(f"[{role}] {total_scraped + 1} jobs scraped: {job_title} at {company} [SAVED]")
                    else:
                        log(f"[{role}] {total_scraped + 1} jobs scraped: {job_title} at {company} [DB FAIL]")

                    jobs_data.append(job_data)
                    total_scraped += 1
                    _stats["new"] += 1

                except Exception as e:
                    continue

            # Next page
            if current_page < max_pages:
                next_btn = await page.query_selector("button[aria-label='Next']")
                if not next_btn:
                    next_btn = await page.query_selector("button[aria-label='View next page']")
                if next_btn:
                    await next_btn.click()
                    await asyncio.sleep(2)
                else:
                    break

        return jobs_data

    except Exception as e:
        log(f"[{role}] Error: {e}")
        return []


async def scrape_linkedin_parallel(
    queries: list[dict],
    time_period: str = "past 24 hours",
    location: str = "All India",
    experience_level: str = "all",
    max_pages: int = 1
) -> int:
    """Scrape all queries in parallel using SEPARATE Chrome windows with SAME session."""

    # Build URLs for each query
    time_map = {"past 24 hours": "r86400", "past week": "r604800", "past month": "r2592000", "anytime": ""}
    loc_map = {
        "All India": "102713980", "Mumbai": "103671728", "Bengaluru": "105214831",
        "Hyderabad": "105556991", "Pune": "101716408", "Chennai": "106164952",
        "Delhi NCR": "106164952"
    }
    # LinkedIn experience level codes:
    # 1=Internship, 2=Entry level, 3=Associate, 4=Mid-Senior, 5=Director, 6=Executive
    exp_map = {
        "fresher": "1,2",
        "internship": "1",
        "entry": "1,2",
        "associate": "1,2,3",
        "mid": "2,3,4",
        "senior": "4,5,6",
        "all": "1,2,3,4,5,6",
    }

    f_TPR = time_map.get(time_period, "r86400")
    geoId = loc_map.get(location, "102713980")
    f_PP = loc_map.get(location, "")
    f_E = exp_map.get(experience_level.lower(), "1,2")  # default: fresher-friendly

    urls = []
    for q in queries[:3]:
        role = q.get("role", q.get("query", ""))

        params = {
            "keywords": role.replace(" ", "%20"),
            "geoId": geoId,
            "sortBy": "R",
            "start": "0",
            "origin": "JOB_SEARCH_PAGE_JOB_FILTER",
            "refresh": "true",
            "spellCorrectionEnabled": "true"
        }

        if f_TPR:
            params["f_TPR"] = f_TPR
        if f_PP and location != "All India":
            params["f_PP"] = f_PP
        if f_E:
            params["f_E"] = f_E.replace(",", ",")

        query_str = "&".join(f"{k}={v}" for k, v in params.items())
        urls.append({
            "url": f"https://www.linkedin.com/jobs/search/?{query_str}",
            "role": role
        })

    # Log the actual URL for verification
    log(f"Experience level filter: {experience_level} → f_E={f_E}")
    log(f"Sample URL: {urls[0]['url']}")

    roles_list = [u["role"] for u in urls]
    log(f"Starting LinkedIn scraper for {len(urls)} roles: {', '.join(roles_list)}")

    user_data_dir = str(Path(__file__).parent.parent.parent / "browser_profile" / "linkedin_chrome")
    Path(user_data_dir).mkdir(parents=True, exist_ok=True)

    # Close ALL existing Chrome instances
    log("Closing all Chrome instances...")
    os.system("taskkill /F /IM chrome.exe 2>nul")
    await asyncio.sleep(3)

    chrome_paths = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    chrome_path = next((p for p in chrome_paths if Path(p).exists()), None)
    if not chrome_path:
        log("Chrome not found!")
        return 0

    # Launch ONE Chrome with saved session and all URLs as tabs
    cdp_port = 9223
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
            
            # Separate each tab into its own Chrome window for visibility
            for i, u in enumerate(urls[:3]):
                if i < len(pages):
                    page = pages[i]
                    # Navigate to the correct URL if needed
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
                    # Create new page if needed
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
    parser = argparse.ArgumentParser(description="LinkedIn Job Scraper (Parallel)")
    parser.add_argument("--queries", type=str, required=True, help="JSON string of queries")
    parser.add_argument("--time-period", type=str, default="past 24 hours")
    parser.add_argument("--location", type=str, default="All India")
    parser.add_argument("--experience-level", type=str, default="fresher")
    parser.add_argument("--max-pages", type=int, default=1)

    args = parser.parse_args()
    queries = json.loads(args.queries)

    count = asyncio.run(scrape_linkedin_parallel(
        queries=queries,
        time_period=args.time_period,
        location=args.location,
        experience_level=args.experience_level,
        max_pages=args.max_pages
    ))

    # Emit structured stats as a parseable JSON line for the API to capture
    stats_line = {
        "found": _stats["found"],
        "new": _stats["new"],
        "duplicates": _stats["duplicates"],
        "db_saved": _stats["db_saved"],
        "db_failures": _stats["db_failures"],
    }
    print(f"STATS_JSON:{json.dumps(stats_line)}", flush=True)
    log(f"Finished scraping {count} jobs from LinkedIn")
