"""
LinkedIn Job Scraper - Scrapes jobs from search URLs
Adapted from D:\Tasks\LinkedIN\linkedin_job_scraper\scraper.py
"""

import os
import json
import time
import asyncio
from pathlib import Path
from datetime import datetime
from playwright.async_api import async_playwright, Page


def clean_text(text: str) -> str:
    """Clean whitespace and newlines from text."""
    if not text:
        return ""
    return " ".join(text.split())


async def scrape_job_details_from_panel(page: Page) -> dict:
    """Scrape job details from the opened details panel."""
    try:
        await asyncio.sleep(1.0)
        details = {}

        title_elem = await page.query_selector(".job-details-jobs-unified-top-card__job-title h1 a")
        if not title_elem:
            title_elem = await page.query_selector(".job-details-jobs-unified-top-card__job-title h1")
        details["job_title_detail"] = clean_text(await title_elem.inner_text()) if title_elem else ""

        company_elem = await page.query_selector(".job-details-jobs-unified-top-card__company-name a")
        details["company_detail"] = clean_text(await company_elem.inner_text()) if company_elem else ""

        logo_elem = await page.query_selector(".job-details-jobs-unified-top-card__container--two-pane img.ivm-view-attr__img--centered")
        details["company_logo_detail"] = await logo_elem.get_attribute("src") if logo_elem else ""

        meta_elem = await page.query_selector(".job-details-jobs-unified-top-card__tertiary-description-container")
        if meta_elem:
            meta_text = await meta_elem.inner_text()
            details["location_meta"] = clean_text(meta_text)
            parts = meta_text.split("·")
            for i, part in enumerate(parts):
                part = part.strip()
                if i == 0:
                    details["location_detail"] = part
                elif "ago" in part.lower() or "hour" in part.lower() or "day" in part.lower() or "week" in part.lower():
                    details["posted_time_detail"] = part
                elif "applicant" in part.lower():
                    details["applicants"] = part

        fit_buttons = await page.query_selector_all(".job-details-fit-level-preferences button")
        workplace_types = []
        for btn in fit_buttons:
            btn_text = (await btn.inner_text()).strip()
            if btn_text:
                workplace_types.append(btn_text)
        details["workplace_types"] = workplace_types

        easy_apply_btn = await page.query_selector("button[data-job-id][aria-label*='Easy Apply']")
        details["has_easy_apply"] = easy_apply_btn is not None

        desc_elem = await page.query_selector(".jobs-description__content")
        if not desc_elem:
            desc_elem = await page.query_selector("#job-details")
        details["job_description"] = clean_text(await desc_elem.inner_text()) if desc_elem else ""

        company_desc_elem = await page.query_selector(".jobs-company__company-description")
        details["about_company"] = clean_text(await company_desc_elem.inner_text()) if company_desc_elem else ""

        company_info_elem = await page.query_selector(".jobs-company__box .t-14")
        if company_info_elem:
            details["company_industry_info"] = clean_text(await company_info_elem.inner_text())

        followers_elem = await page.query_selector(".jobs-company__box .artdeco-entity-lockup__subtitle")
        if followers_elem:
            details["company_followers"] = clean_text(await followers_elem.inner_text())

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

        salary_elem = await page.query_selector("#SALARY")
        if salary_elem:
            salary_text = await salary_elem.inner_text()
            if salary_text.strip():
                details["salary_info"] = clean_text(salary_text)

        return details

    except Exception as e:
        print(f"      Error scraping details: {e}")
        return {}


async def _scrape_jobs_from_page(page: Page, max_pages: int, role: str) -> list[dict]:
    """Scrape jobs from an already-loaded page."""
    jobs_data = []
    current_page = 1

    while current_page <= max_pages:
        print(f"\n   Scraping page {current_page}...")
        await asyncio.sleep(2)

        # Scroll to load jobs
        last_job_count = 0
        scroll_attempts = 0
        max_scroll_attempts = 30
        no_new_jobs_count = 0

        while scroll_attempts < max_scroll_attempts:
            job_list_ul = await page.query_selector("ul.MfXGAIgCsgdAQrmAinvfoMrJPEEsCYmMk")
            if job_list_ul:
                box = await job_list_ul.bounding_box()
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
            current_cards = await page.query_selector_all("li.scaffold-layout__list-item")
            current_count = len(current_cards)

            if current_count == last_job_count:
                no_new_jobs_count += 1
                if no_new_jobs_count >= 5:
                    break
            else:
                no_new_jobs_count = 0

            last_job_count = current_count
            scroll_attempts += 1

        # Extract job cards
        job_cards = await page.query_selector_all("li.scaffold-layout__list-item")
        if not job_cards:
            job_cards = await page.query_selector_all("div[data-job-id]")

        jobs_on_page = 0
        for job_card in job_cards:
            try:
                await job_card.scroll_into_view_if_needed()
                await asyncio.sleep(0.2)

                job_id_elem = await job_card.query_selector("div[data-job-id]")
                if not job_id_elem:
                    job_id = await job_card.get_attribute("data-occludable-job-id")
                    if not job_id:
                        continue
                else:
                    job_id = await job_id_elem.get_attribute("data-job-id")

                if job_id and any(j["job_id"] == job_id for j in jobs_data):
                    continue

                title_elem = await job_card.query_selector(".artdeco-entity-lockup__title a")
                job_title = clean_text(await title_elem.inner_text()) if title_elem else "Unknown"

                company_elem = await job_card.query_selector(".artdeco-entity-lockup__subtitle")
                company = clean_text(await company_elem.inner_text()) if company_elem else "Unknown"

                # Skip already applied jobs
                applied_elem = await job_card.query_selector("li.job-card-container__footer-job-state:has-text('Applied')")
                if applied_elem:
                    print(f"   [Skipping] {job_title} at {company} - Already applied")
                    continue

                job_url = await title_elem.get_attribute("href") if title_elem else ""
                if job_url and not job_url.startswith("http"):
                    job_url = "https://www.linkedin.com" + job_url

                location_elem = await job_card.query_selector(".job-card-container__metadata-wrapper li")
                location = clean_text(await location_elem.inner_text()) if location_elem else ""

                time_elem = await job_card.query_selector("time")
                posted_time = await time_elem.inner_text() if time_elem else ""
                posted_datetime = await time_elem.get_attribute("datetime") if time_elem else ""

                easy_apply_elem = await job_card.query_selector("li:has-text('Easy Apply')")
                has_easy_apply = easy_apply_elem is not None

                promoted_elem = await job_card.query_selector("li:has-text('Promoted')")
                is_promoted = promoted_elem is not None

                viewed_elem = await job_card.query_selector("li:has-text('Viewed')")
                is_viewed = viewed_elem is not None

                insight_elem = await job_card.query_selector(".job-card-container__job-insight-text")
                insight = clean_text(await insight_elem.inner_text()) if insight_elem else ""

                logo_elem = await job_card.query_selector("img.ivm-view-attr__img--centered")
                company_logo = await logo_elem.get_attribute("src") if logo_elem else ""

                print(f"   [Job {jobs_on_page + 1}] {job_title} at {company}")
                print(f"      Location: {location}, Easy Apply: {has_easy_apply}")

                job_data = {
                    "job_id": job_id,
                    "job_title": job_title,
                    "company": company,
                    "location": location,
                    "posted_time": posted_time,
                    "posted_datetime": posted_datetime,
                    "job_url": job_url,
                    "company_logo": company_logo,
                    "has_easy_apply": has_easy_apply,
                    "is_promoted": is_promoted,
                    "is_viewed": is_viewed,
                    "insight": insight,
                    "page": current_page,
                    "scraped_at": datetime.now().isoformat(),
                }

                # Scrape details from panel
                if title_elem:
                    print("      Opening details...")
                    await title_elem.click()
                    await asyncio.sleep(1.0)
                    details = await scrape_job_details_from_panel(page)
                    if details:
                        job_data.update(details)

                jobs_data.append(job_data)
                jobs_on_page += 1

            except Exception as e:
                print(f"      Error scraping job: {e}")
                continue

        # Navigate to next page
        if current_page < max_pages:
            print(f"\n   Moving to page {current_page + 1}...")
            next_btn = await page.query_selector("button[aria-label='View next page']")
            if not next_btn:
                next_btn = await page.query_selector("button[aria-label='Next']")
            
            if next_btn:
                await next_btn.click()
                await asyncio.sleep(3)
            else:
                print("   No next page button found.")
                break

        current_page += 1

    return jobs_data


async def scrape_linkedin_jobs(urls: list[dict], max_pages: int = 1, output_dir: str = None) -> dict:
    """
    Scrape jobs from multiple LinkedIn search URLs in parallel (3 tabs in 1 browser).
    
    Args:
        urls: List of dicts with {"role": str, "url": str}
        max_pages: Max pages to scrape per URL (default: 1)
        output_dir: Output directory for JSON files
    
    Returns:
        Dict mapping role -> list of jobs
    """
    import subprocess
    import tempfile
    import glob as gb

    user_data_dir = str(Path(__file__).parent.parent.parent / "browser_profile" / "linkedin_chrome")

    if not os.path.exists(user_data_dir):
        print("No saved LinkedIn session found. Please login first.")
        return {}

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
        return {}

    # Close any existing Chrome processes
    print("Closing existing Chrome instances...")
    os.system("taskkill /F /IM chrome.exe 2>nul")
    await asyncio.sleep(3)

    # Launch Chrome with all URLs as tabs
    cdp_port = 9223
    urls_to_open = [item['url'] for item in urls]
    
    print(f"\nOpening {len(urls)} search tabs...")
    chrome_cmd = [
        chrome_path,
        f'--user-data-dir={user_data_dir}',
        f'--remote-debugging-port={cdp_port}',
        '--no-first-run',
        '--no-default-browser-check',
    ] + urls_to_open

    subprocess.Popen(chrome_cmd)
    await asyncio.sleep(5)  # Wait for Chrome to fully load

    # Now connect via Playwright CDP and scrape
    print("Connecting to Chrome for scraping...\n")
    
    try:
        playwright = await async_playwright().start()
        browser = await playwright.chromium.connect_over_cdp(f"http://localhost:{cdp_port}")
        
        contexts = browser.contexts
        if not contexts:
            print("No browser contexts found")
            await playwright.stop()
            return {}
        
        context = contexts[0]
        pages = context.pages

        results = {}

        # Scrape each URL in sequence (LinkedIn blocks parallel scraping)
        for i, item in enumerate(urls):
            print(f"\n{'='*60}")
            print(f"SCRAPING {i+1}/{len(urls)}: {item['role']}")
            print(f"{'='*60}")

            # Find or create page for this URL
            if i < len(pages):
                page = pages[i]
            else:
                page = await context.new_page()

            print(f"Navigating to: {item['url']}")
            await page.goto(item['url'], wait_until="domcontentloaded", timeout=60000)
            await asyncio.sleep(3)

            # Scrape jobs from this page
            jobs = await _scrape_jobs_from_page(page, max_pages, item['role'])
            results[item['role']] = jobs

            print(f"\n✓ Scraped {len(jobs)} jobs for {item['role']}")

        # Save results
        if output_dir:
            OUTPUT_DIR = Path(output_dir)
            OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

            for role, jobs in results.items():
                output_file = OUTPUT_DIR / f"jobs_{role.replace(' ', '_').lower()}_{timestamp}.json"
                with open(output_file, "w", encoding="utf-8") as f:
                    json.dump(jobs, f, indent=2, ensure_ascii=False)
                print(f"\n✓ Saved {len(jobs)} jobs to {output_file}")

            # Combined file
            all_jobs = []
            for jobs in results.values():
                all_jobs.extend(jobs)
            
            combined_file = OUTPUT_DIR / f"all_jobs_{timestamp}.json"
            with open(combined_file, "w", encoding="utf-8") as f:
                json.dump(all_jobs, f, indent=2, ensure_ascii=False)
            print(f"\n✓ Combined {len(all_jobs)} jobs to {combined_file}")

        await browser.close()
        await playwright.stop()
        
        # Close Chrome completely
        print("\nClosing Chrome...")
        os.system("taskkill /F /IM chrome.exe 2>nul")
        
        return results

    except Exception as e:
        print(f"Error during scraping: {e}")
        import traceback
        traceback.print_exc()
        return {}
