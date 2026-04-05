"""
Job Recommender - AI-powered job matching based on parsed resume
Compares scraped jobs against user profile and recommends matches.
"""

import json
import asyncio
from pathlib import Path
from datetime import datetime
from groq import Groq


class JobRecommender:
    """AI-powered job recommender that matches jobs to user profile."""

    def __init__(self, api_key: str = None):
        import os
        self.api_key = api_key or os.getenv("GROQ_API_KEY", "")
        if not self.api_key:
            raise ValueError("GROQ_API_KEY not set. Please configure it in .env")
        self.client = Groq(api_key=self.api_key)

    def _build_prompt(self, user_profile: dict, job: dict) -> str:
        """Build precise AI prompt for job matching."""
        return f"""You are an expert job matcher. Compare this job against the user's profile and return ONLY "YES" or "NO".

USER PROFILE:
- Name: {user_profile.get('name', 'Unknown')}
- Role: {user_profile.get('role', 'Unknown')}
- Skills: {', '.join(user_profile.get('skills', []))}
- Experience: {user_profile.get('experience', 'fresher')}
- Work Experience: {json.dumps(user_profile.get('work_experience', []), indent=2)}
- Education: {json.dumps(user_profile.get('education', []), indent=2)}
- Certifications: {', '.join(user_profile.get('certifications', []))}
- Languages: {', '.join(user_profile.get('languages', []))}

JOB DETAILS:
- Title: {job.get('job_title', job.get('job_title_detail', 'Unknown'))}
- Company: {job.get('company', job.get('company_detail', 'Unknown'))}
- Location: {job.get('location', job.get('location_detail', 'Unknown'))}
- Description: {job.get('job_description', '')[:3000]}
- Salary: {job.get('salary', job.get('salary_info', ''))}
- Job Type: {job.get('job_type_detail', job.get('job_type', ''))}
- Skills/Requirements: {job.get('workplace_types', [])}

MATCHING RULES:
1. Check if job title/role matches user's target role or is closely related
2. Check if required skills overlap with user's skills (at least 30% match)
3. Check if experience level matches (fresher vs senior roles)
4. Check if job description mentions requirements that user fulfills
5. Consider certifications and education if mentioned in job

STRICT CRITERIA:
- NO if job requires 3+ years experience and user is fresher
- NO if job is completely unrelated (e.g., marketing, sales for tech user)
- NO if job requires specific tech stack user doesn't have ANY of
- YES if role matches, skills overlap 30%+, experience level compatible
- YES if job is for fresher/junior and user is fresher
- YES if job mentions "train", "fresher", "junior", "intern" and user is fresher

Return ONLY "YES" or "NO" - no explanations, no extra text."""

    async def evaluate_job(self, user_profile: dict, job: dict) -> str:
        """
        Evaluate a single job against user profile.
        
        Returns:
            "YES" or "NO"
        """
        prompt = self._build_prompt(user_profile, job)

        try:
            response = await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: self.client.chat.completions.create(
                    model="llama-3.1-8b-instant",
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0.1,
                    max_tokens=10,
                    stream=False
                )
            )

            result = response.choices[0].message.content.strip().upper()
            
            # Extract YES/NO
            if "YES" in result:
                return "YES"
            elif "NO" in result:
                return "NO"
            else:
                print(f"  ⚠ Unexpected response: {result}, defaulting to NO")
                return "NO"

        except Exception as e:
            print(f"  ⚠ Error evaluating job: {e}")
            return "NO"

    async def recommend_jobs(self, user_profile: dict, jobs: list[dict], batch_size: int = 10) -> list[dict]:
        """
        Recommend jobs that match user profile.
        
        Args:
            user_profile: Parsed resume data
            jobs: List of job dictionaries (LinkedIn + Indeed format)
            batch_size: Process jobs in batches to avoid rate limits
            
        Returns:
            List of recommended job dictionaries (original format preserved)
        """
        print(f"\n{'='*60}")
        print("AI JOB RECOMMENDATION ENGINE")
        print(f"{'='*60}")
        print(f"User: {user_profile.get('name', 'Unknown')}")
        print(f"Role: {user_profile.get('role', 'Unknown')}")
        print(f"Skills: {', '.join(user_profile.get('skills', [])[:5])}...")
        print(f"Total jobs to evaluate: {len(jobs)}")
        print(f"{'='*60}")

        recommended = []
        rejected_count = 0

        for i in range(0, len(jobs), batch_size):
            batch = jobs[i:i + batch_size]
            batch_num = (i // batch_size) + 1
            total_batches = (len(jobs) + batch_size - 1) // batch_size

            print(f"\nProcessing batch {batch_num}/{total_batches}...")

            for job in batch:
                job_title = job.get('job_title', job.get('job_title_detail', 'Unknown'))
                company = job.get('company', job.get('company_detail', 'Unknown'))

                print(f"  Evaluating: {job_title} at {company}...", end=" ", flush=True)

                result = await self.evaluate_job(user_profile, job)

                if result == "YES":
                    recommended.append(job)
                    print(f"✅ YES")
                else:
                    rejected_count += 1
                    print(f"❌ NO")

                # Small delay to avoid rate limits
                await asyncio.sleep(0.5)

        # Summary
        print(f"\n{'='*60}")
        print("RECOMMENDATION SUMMARY")
        print(f"{'='*60}")
        print(f"Total jobs evaluated: {len(jobs)}")
        print(f"Recommended: {len(recommended)}")
        print(f"Rejected: {rejected_count}")
        print(f"Match rate: {len(recommended)/len(jobs)*100:.1f}%" if jobs else "0%")
        print(f"{'='*60}")

        return recommended

    def save_recommendations(self, recommended: list[dict], output_path: str):
        """Save recommended jobs to JSON (original format preserved)."""
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(recommended, f, indent=2, ensure_ascii=False)
        print(f"\n✓ Saved {len(recommended)} recommended jobs to: {output_path}")


async def main():
    """Run job recommender."""
    import sys
    import sqlite3
    sys.path.insert(0, str(Path(__file__).parent.parent.parent))

    data_dir = Path(__file__).parent.parent.parent / "data"
    
    # Load user profile from SQLite
    db_path = data_dir / "users.db"
    if not db_path.exists():
        print("No user profile found. Please parse resume first.")
        print("Run: python app/utils/resume_parser.py <your_resume.pdf>")
        return

    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.execute("SELECT * FROM users ORDER BY created_at DESC LIMIT 1")
        row = cursor.fetchone()

    if not row:
        print("No users found in database.")
        return

    user_profile = json.loads(row['parsed_resume'])
    print(f"\n✓ Loaded user profile: {user_profile.get('name', 'Unknown')}")

    # Load scraped jobs from all JSON files in scraped_jobs directory
    scraped_dir = data_dir / "scraped_jobs"
    if not scraped_dir.exists():
        print("No scraped jobs found. Please scrape jobs first.")
        return

    all_jobs = []

    # Load all job files
    for file in sorted(scraped_dir.glob("*.json")):
        try:
            with open(file, "r", encoding="utf-8") as f:
                jobs = json.load(f)
                if isinstance(jobs, list):
                    all_jobs.extend(jobs)
                    print(f"✓ Loaded {len(jobs)} jobs from {file.name}")
                else:
                    print(f"  ⚠ Skipping {file.name} - not a list")
        except Exception as e:
            print(f"  ⚠ Error loading {file.name}: {e}")

    if not all_jobs:
        print("No jobs found to recommend.")
        return

    print(f"\n✓ Total jobs to evaluate: {len(all_jobs)}")

    # Run recommender
    recommender = JobRecommender()
    recommended = await recommender.recommend_jobs(user_profile, all_jobs)

    # Save recommendations
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = data_dir / f"recommended_jobs_{timestamp}.json"
    recommender.save_recommendations(recommended, str(output_path))

    # Print top recommendations
    if recommended:
        print(f"\n{'='*60}")
        print("TOP RECOMMENDATIONS")
        print(f"{'='*60}")
        for i, job in enumerate(recommended[:10], 1):
            title = job.get('job_title', job.get('job_title_detail', 'Unknown'))
            company = job.get('company', job.get('company_detail', 'Unknown'))
            location = job.get('location', job.get('location_detail', ''))
            print(f"{i}. {title}")
            print(f"   Company: {company}")
            print(f"   Location: {location}\n")


if __name__ == "__main__":
    asyncio.run(main())
