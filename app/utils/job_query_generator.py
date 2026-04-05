"""
Job Query Generator - Creates search queries from parsed resume
"""

import sqlite3
import json
from pathlib import Path
from datetime import datetime
from groq import Groq

DB_PATH = Path(__file__).parent.parent.parent / "data" / "users.db"


class JobQueryGenerator:
    """Generates job search queries from parsed resume."""

    def __init__(self, api_key: str = None):
        import os
        self.api_key = api_key or os.getenv("GROQ_API_KEY", "")
        if not self.api_key:
            raise ValueError("GROQ_API_KEY not set. Please configure it in .env")
        self.client = Groq(api_key=self.api_key)
        self._init_db()

    def _init_db(self):
        """Initialize SQLite database."""
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT,
                    email TEXT UNIQUE,
                    phone TEXT,
                    parsed_resume TEXT,
                    search_queries TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

    def generate_queries(self, parsed_resume: dict) -> list[dict]:
        """
        Generate 2-3 job search query formats from parsed resume.

        Returns:
            List of dicts: [{role, experience, time_period, query, location}]
        """
        # Calculate experience from work_experience ONLY
        work_exp = parsed_resume.get('work_experience', [])
        experience = self._calculate_experience(work_exp)

        # Extract and match location
        location_name = parsed_resume.get('location', '')
        location_id = self._match_location(location_name)

        # Generate role variations
        role = parsed_resume.get('role', '')
        short_roles = self._generate_role_variations(role)

        # Generate 3 queries with same location
        queries = []
        for i, role_var in enumerate(short_roles[:3], 1):
            queries.append({
                "role": role_var,
                "experience": experience,
                "location": location_name if location_id else "",
                "location_id": location_id,
                "time_period": "past 24 hours",
                "query": role_var
            })

        return queries

    def _match_location(self, resume_location: str) -> str:
        """Match resume location to nearest supported LinkedIn location."""
        if not resume_location:
            return ""

        # Location mapping (LinkedIn ID -> city names/aliases)
        location_map = {
            "105214831": ["bengaluru", "bangalore", "blr"],
            "105556991": ["hyderabad", "hyd"],
            "113968072": ["pune division", "maharashtra"],
            "106164952": ["chennai", "madras"],
            "104869687": ["bengaluru east", "whitefield", "electronic city"],
            "106888327": ["noida", "greater noida", "delhi ncr"],
            "103671728": ["mumbai", "navi mumbai", "thane", "andheri", "borivali"],
            "101716408": ["pune city", "pune", "hinjewadi", "wakad"],
            "107704894": ["jaipur", "rajasthan"],
            "110308773": ["kolkata", "calcutta"],
            "115873252": ["bangalore urban", "bangalore urban district"],
            "104878698": ["bhopal", "mp", "madhya pradesh"],
        }

        resume_lower = resume_location.lower()

        # Try to match
        for loc_id, aliases in location_map.items():
            for alias in aliases:
                if alias in resume_lower:
                    return loc_id

        return ""

    def _generate_role_variations(self, role: str) -> list[str]:
        """Generate short, job-search friendly role variations."""
        role_lower = role.lower()

        variations = []

        if 'artificial intelligence' in role_lower and 'machine learning' in role_lower:
            variations = ['AI Engineer', 'ML Engineer', 'Python Developer']
        elif 'artificial intelligence' in role_lower:
            variations = ['AI Engineer', 'AI Developer', 'Python Developer']
        elif 'machine learning' in role_lower:
            variations = ['ML Engineer', 'Data Scientist', 'Python Developer']
        elif 'software' in role_lower:
            variations = ['Software Engineer', 'Full Stack Developer', 'Backend Developer']
        elif 'data' in role_lower:
            variations = ['Data Scientist', 'Data Analyst', 'Data Engineer']
        else:
            variations = [role, role.split()[0] + ' Engineer', 'Software Engineer']

        return variations[:3]

    def _calculate_experience(self, work_experience: list) -> str:
        """Calculate total experience from work experience only."""
        import re

        if not work_experience:
            return "fresher"

        total_months = 0
        for exp in work_experience:
            duration = exp.get('duration', '')
            if not duration:
                continue

            # Extract months/years from duration string
            months_match = re.search(r'(\d+)\s*[Mm]onth', duration)
            years_match = re.search(r'(\d+)\s*[Yy]ear', duration)

            if months_match:
                total_months += int(months_match.group(1))
            elif years_match:
                total_months += int(years_match.group(1)) * 12
            else:
                # Try to parse date ranges like "10/2025– 12/2025"
                dates = re.findall(r'(\d{1,2})/(\d{4})', duration)
                if len(dates) >= 2:
                    from datetime import datetime
                    start = datetime(int(dates[0][1]), int(dates[0][0]), 1)
                    end = datetime(int(dates[1][1]), int(dates[1][0]), 1)
                    total_months += max(0, (end.year - start.year) * 12 + (end.month - start.month))

        # Convert to year format
        if total_months < 12:
            return "fresher"
        else:
            years = total_months // 12
            return f"{years} year"

    def save_user(self, parsed_resume: dict, search_queries: list[dict]) -> int:
        """Save user with parsed resume and queries to DB."""
        email = parsed_resume.get('email', '')

        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.execute(
                """INSERT OR REPLACE INTO users 
                   (name, email, phone, parsed_resume, search_queries)
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    parsed_resume.get('name', ''),
                    email,
                    parsed_resume.get('phone', ''),
                    json.dumps(parsed_resume),
                    json.dumps(search_queries)
                )
            )
            return cursor.lastrowid

    def get_user_by_email(self, email: str) -> dict | None:
        """Get user data from DB if already parsed."""
        with sqlite3.connect(DB_PATH) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute("SELECT * FROM users WHERE email = ?", (email,))
            row = cursor.fetchone()

            if row:
                return {
                    'id': row['id'],
                    'name': row['name'],
                    'email': row['email'],
                    'parsed_resume': json.loads(row['parsed_resume']),
                    'search_queries': json.loads(row['search_queries']),
                    'created_at': row['created_at']
                }
            return None


def generate_job_queries(parsed_resume: dict) -> list[dict]:
    """Quick function to generate and save job queries."""
    generator = JobQueryGenerator()

    # Check if user already exists
    email = parsed_resume.get('email', '')
    if email:
        existing = generator.get_user_by_email(email)
        if existing:
            print(f"✓ Found existing user: {existing['name']}")
            return existing['search_queries']

    # Generate new queries
    queries = generator.generate_queries(parsed_resume)
    generator.save_user(parsed_resume, queries)
    return queries


if __name__ == '__main__':
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent.parent))
    from app.utils.resume_parser import parse_resume

    if len(sys.argv) < 2:
        print("Usage: python job_query_generator.py <resume.pdf>")
        sys.exit(1)

    print("Parsing resume...")
    parsed = parse_resume(sys.argv[1])
    print(f"✓ Parsed: {parsed.get('name', 'Unknown')}\n")

    print("Generating job search queries...")
    queries = generate_job_queries(parsed)

    print("\n=== JOB SEARCH QUERIES ===\n")
    for i, q in enumerate(queries, 1):
        print(f"{i}. Role: {q['role']}")
        print(f"   Experience: {q['experience']}")
        print(f"   Time Period: {q['time_period']}")
        print(f"   Query: {q['query']}\n")
