"""
LinkedIn Job Search - Loads user from DB, opens search URLs, and scrapes jobs
"""

import asyncio
import sqlite3
import json
import sys
from pathlib import Path
from datetime import datetime

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from app.scraper.linkedin_scraper import LinkedInJobScraper
from app.scraper.job_scraper import scrape_linkedin_jobs

DB_PATH = Path(__file__).parent.parent.parent / "data" / "users.db"
OUTPUT_DIR = Path(__file__).parent.parent.parent / "data" / "scraped_jobs"


def get_latest_user() -> dict | None:
    """Get latest user from DB."""
    if not DB_PATH.exists():
        print("No users found. Please parse a resume first.")
        print("Run: python app/utils/resume_parser.py <your_resume.pdf>")
        return None

    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.execute("SELECT * FROM users ORDER BY created_at DESC LIMIT 1")
        row = cursor.fetchone()

    if row:
        return {
            'id': row['id'],
            'name': row['name'],
            'email': row['email'],
            'parsed_resume': json.loads(row['parsed_resume']),
            'search_queries': json.loads(row['search_queries']),
        }
    return None


async def main():
    """Main entry point."""
    user = get_latest_user()
    if not user:
        sys.exit(1)

    print(f"\nWelcome {user['name']}!")
    print(f"Starting job search...\n")

    # Generate URLs
    scraper = LinkedInJobScraper()
    
    user_data = user['parsed_resume']
    user_data['search_queries'] = user['search_queries']

    queries = user_data.get('search_queries', [])
    if not queries:
        print("No search queries found.")
        sys.exit(1)

    print("="*50)
    print("LINKEDIN JOB SEARCH PREFERENCES")
    print("="*50)

    time_period = scraper.ask_time_period()
    location_ids = scraper.ask_locations()

    # Build URLs
    urls = []
    for q in queries[:3]:
        url = scraper.build_url(q['role'], q['experience'], time_period, location_ids)
        location_name = ", ".join([
            loc["name"] for loc in scraper.LOCATIONS.values() 
            if loc["id"] in location_ids
        ]) if location_ids else "All India"
        urls.append({"role": q['role'], "url": url, "location": location_name})

    print("\n" + "="*60)
    print("GENERATED LINKEDIN JOB SEARCH LINKS")
    print("="*60)

    for i, item in enumerate(urls, 1):
        print(f"\n{i}. {item['role']} ({item['location']})")
        print(f"   {item['url']}")

    # Scrape jobs from all 3 URLs
    print("\n\n" + "="*60)
    print("STARTING JOB SCRAPING")
    print("="*60)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    
    results = await scrape_linkedin_jobs(urls, max_pages=1, output_dir=str(OUTPUT_DIR))

    # Summary
    total = sum(len(jobs) for jobs in results.values())
    print("\n\n" + "="*60)
    print("SCRAPING COMPLETE")
    print("="*60)
    print(f"Total jobs scraped: {total}")
    print(f"Saved in: {OUTPUT_DIR}")


if __name__ == "__main__":
    asyncio.run(main())
