"""
Advanced Hybrid Job Recommender System
Implements Modules 1.0-6.0 from Recommendation Systems Curriculum:
- 1.0: Implicit Feedback (salary, location, Easy Apply, remote)
- 3.0: Content-Based Filtering (TF-IDF + Cosine Similarity)
- 4.0: Knowledge-Based Filtering (Constraint-Based Rules)
- 5.0: Cascade Pipeline Hybrid Design
- 6.0: Evaluation Metrics (Precision@K, Diversity, Coverage, Serendipity)
"""

import json
import logging
import re
import sqlite3
import asyncio
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Tuple
from collections import Counter

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class AdvancedHybridRecommender:
    """
    Production-grade cascade hybrid recommender system.
    
    Pipeline (Module 5.0: Pipelined hybridization design):
    1. Content-Based Filter (Module 3.0) - Remove irrelevant
    2. Knowledge-Based Scoring (Module 4.0) - Rank by constraints
    3. Implicit Signals (Module 1.0) - Personalize with preferences
    4. Final Cascade Score + Evaluation (Module 6.0)
    """

    # Cascade thresholds (Module 5.0: Pipeline design)
    CONTENT_FILTER_THRESHOLD = 0.05  # No content filter (use all jobs)
    RECOMMEND_THRESHOLD = 0.35  # Final recommendation threshold
    
    # Cascade weights
    CONTENT_WEIGHT = 0.30
    KNOWLEDGE_WEIGHT = 0.45
    IMPLICIT_WEIGHT = 0.25

    # Knowledge-based constraints (Module 4.0)
    EXPERIENCE_MULTIPLIERS = {
        "fresher": {"fresher": 1.0, "intern": 0.9, "junior": 0.7, "mid": 0.3, "senior": 0.0},
        "1 year": {"fresher": 0.7, "intern": 0.8, "junior": 1.0, "mid": 0.6, "senior": 0.2},
        "2 year": {"fresher": 0.2, "intern": 0.4, "junior": 0.8, "mid": 1.0, "senior": 0.5},
        "3 year": {"fresher": 0.0, "intern": 0.1, "junior": 0.5, "mid": 0.9, "senior": 0.8},
        "4+ year": {"fresher": 0.0, "intern": 0.0, "junior": 0.2, "mid": 0.7, "senior": 1.0},
    }

    def __init__(self, user_location: str = None):
        self.user_location = user_location or ""
        self.vectorizer = TfidfVectorizer(
            max_features=5000,
            stop_words='english',
            ngram_range=(1, 2),
            min_df=1,
            max_df=0.95
        )

    def _extract_user_text(self, user_profile: dict) -> str:
        """Module 3.0: Content representation - User profile text."""
        texts = []
        
        role = user_profile.get('role', '')
        if role:
            texts.append(role)
        
        skills = user_profile.get('skills', [])
        if skills:
            texts.append(' '.join(skills))
        
        work_exp = user_profile.get('work_experience', [])
        for exp in work_exp:
            desc = exp.get('description', '')
            if desc:
                texts.append(desc)
        
        projects = user_profile.get('projects', [])
        for proj in projects:
            desc = proj.get('description', '')
            techs = ' '.join(proj.get('technologies', []))
            texts.append(f"{desc} {techs}")
        
        certs = user_profile.get('certifications', [])
        if certs:
            texts.append(' '.join(certs))
        
        education = user_profile.get('education', [])
        for edu in education:
            degree = edu.get('degree', '')
            texts.append(degree)
        
        return ' '.join(texts)

    def _extract_job_text(self, job: dict) -> str:
        """Module 3.0: Content representation - Job text."""
        texts = []
        
        title = job.get('job_title', job.get('job_title_detail', ''))
        if title:
            texts.append(title)
        
        desc = job.get('job_description', '')
        if desc:
            texts.append(desc)
        
        about = job.get('about_company', '')
        if about:
            texts.append(about)
        
        workplace = job.get('workplace_types', [])
        if workplace:
            texts.append(' '.join(workplace))
        
        insight = job.get('insight', '')
        if insight:
            texts.append(insight)
        
        return ' '.join(texts)

    def _compute_content_similarity(self, user_profile: dict, jobs: list[dict]) -> np.ndarray:
        """Module 3.0: Content-Based Filtering (TF-IDF + Cosine Similarity)."""
        logger.info("Step 1/4: Computing TF-IDF content similarity...")
        
        user_text = self._extract_user_text(user_profile)
        job_texts = [self._extract_job_text(job) for job in jobs]
        
        corpus = [user_text] + job_texts
        valid_indices = [i for i, doc in enumerate(corpus) if doc.strip()]
        valid_corpus = [corpus[i] for i in valid_indices]
        
        if len(valid_corpus) < 2:
            logger.warning("Not enough text for TF-IDF")
            return np.zeros(len(jobs))
        
        tfidf_matrix = self.vectorizer.fit_transform(valid_corpus)
        user_vector = tfidf_matrix[0:1]
        job_vectors = tfidf_matrix[1:]
        similarities = cosine_similarity(user_vector, job_vectors).flatten()
        similarities = np.clip(similarities, 0, 1)
        
        logger.info(f"  Content similarity range: [{similarities.min():.3f}, {similarities.max():.3f}]")
        return similarities

    def _detect_experience_level(self, job_text: str) -> str:
        """Module 4.0: Knowledge representation - Detect experience level."""
        job_lower = job_text.lower()
        
        if any(term in job_lower for term in ['fresher', 'fresh graduate', 'entry level', '0-1 year', '0-2 years', 'no experience', 'trainee', 'internship', 'intern']):
            return 'fresher'
        elif any(term in job_lower for term in ['1-2 year', '1-3 year', '2 year', 'junior', 'jr.']):
            return 'junior'
        elif any(term in job_lower for term in ['3-5 year', '4-6 year', '5+ year', 'mid-level', 'mid level', 'mid-senior']):
            return 'mid'
        elif any(term in job_lower for term in ['5-8 year', '7+ year', '8+ year', '10+ year', 'senior', 'sr.', 'lead', 'principal', 'architect']):
            return 'senior'
        else:
            return 'junior'

    def _compute_knowledge_score(self, user_profile: dict, jobs: list[dict]) -> np.ndarray:
        """Module 4.0: Knowledge-Based Filtering (Constraint-Based)."""
        logger.info("Step 2/4: Computing knowledge-based constraint scores...")
        
        scores = []
        user_exp = user_profile.get('experience', 'fresher').lower()
        user_skills = set([s.lower() for s in user_profile.get('skills', [])])
        user_role = user_profile.get('role', '').lower()
        
        for job in jobs:
            score = 0.0
            job_text = self._extract_job_text(job).lower()
            job_title = job.get('job_title', job.get('job_title_detail', '')).lower()
            
            # 1. Experience level compatibility (40%)
            job_exp_level = self._detect_experience_level(job_text)
            exp_matrix = self.EXPERIENCE_MULTIPLIERS.get(user_exp, self.EXPERIENCE_MULTIPLIERS["fresher"])
            exp_score = exp_matrix.get(job_exp_level, 0.0)
            score += exp_score * 0.4
            
            # 2. Role relevance (30%)
            role_keywords = ['ai', 'ml', 'machine learning', 'artificial intelligence', 'python', 'data', 'engineer', 'developer', 'software']
            role_matches = sum(1 for kw in role_keywords if kw in user_role or kw in job_title)
            role_score = min(role_matches / 3.0, 1.0)
            score += role_score * 0.3
            
            # 3. Fresher-friendly (15%)
            fresher_friendly = any(term in job_text for term in ['fresher', 'train', 'junior', 'entry level', 'intern', 'learn', 'mentor', 'guidance'])
            if user_exp == 'fresher' and fresher_friendly:
                score += 0.15
            elif user_exp != 'fresher':
                score += 0.15
            
            # 4. Skill overlap (15%)
            job_skills = set(re.findall(r'\b(?:python|java|javascript|react|node|sql|aws|azure|docker|kubernetes|tensorflow|pytorch|langchain|llm|rag|nlp|ml|ai|git|api|rest)\b', job_text))
            if user_skills and job_skills:
                overlap = len(user_skills & job_skills)
                skill_score = min(overlap / max(len(user_skills), 1), 1.0)
                score += skill_score * 0.15
            
            scores.append(min(score, 1.0))
        
        logger.info(f"  Knowledge score range: [{min(scores):.3f}, {max(scores):.3f}]")
        return np.array(scores)

    def _compute_implicit_score(self, user_profile: dict, jobs: list[dict]) -> np.ndarray:
        """
        Module 1.0: Implicit Feedback Scoring.
        Uses behavioral signals: salary match, location, Easy Apply, remote work.
        """
        logger.info("Step 3/4: Computing implicit feedback signals...")
        
        scores = []
        user_exp = user_profile.get('experience', 'fresher').lower()
        user_loc = self.user_location.lower() if self.user_location else ""
        
        for job in jobs:
            score = 0.0
            job_loc = job.get('location', job.get('location_detail', '')).lower()
            job_text = self._extract_job_text(job).lower()
            
            # 1. Salary match (fresher market rate: ₹15k-₹50k/month) (30%)
            salary_text = job.get('salary', job.get('salary_info', '')).lower()
            if salary_text:
                # Check if salary is reasonable for fresher
                if any(term in salary_text for term in ['₹15', '₹20', '₹25', '₹30', '₹35', '₹40', '₹50', '₹60', '₹70']):
                    score += 0.30
                elif any(term in salary_text for term in ['₹1', '₹2', '₹3', '₹4', '₹5', '₹6', '₹7', '₹8', '₹9']):
                    # Likely LPA (lakhs per annum) - check range
                    if 'lakh' in salary_text or 'lpa' in salary_text:
                        score += 0.25
                    else:
                        score += 0.15
                else:
                    score += 0.10
            
            # 2. Location match (25%)
            if user_loc and job_loc:
                user_city = user_loc.split(',')[0].strip() if ',' in user_loc else user_loc
                job_city = job_loc.split(',')[0].strip() if ',' in user_loc else job_loc
                if user_city in job_loc or job_city in user_loc:
                    score += 0.25
                elif 'india' in job_loc and 'remote' not in job_loc:
                    score += 0.10  # Same country
                else:
                    score += 0.05
            else:
                score += 0.15  # No location preference
            
            # 3. Easy Apply available (fresher preference) (25%)
            has_easy_apply = job.get('has_easy_apply', job.get('has_easy_apply_panel', False))
            if has_easy_apply and user_exp == 'fresher':
                score += 0.25
            elif has_easy_apply:
                score += 0.15
            else:
                score += 0.05
            
            # 4. Remote/Hybrid preference (20%)
            is_remote = 'remote' in job_loc or 'work from home' in job_text
            is_hybrid = 'hybrid' in job_loc or 'hybrid' in job_text
            if is_remote:
                score += 0.20
            elif is_hybrid:
                score += 0.15
            else:
                score += 0.10
            
            scores.append(min(score, 1.0))
        
        logger.info(f"  Implicit score range: [{min(scores):.3f}, {max(scores):.3f}]")
        return np.array(scores)

    def recommend_jobs(self, user_profile: dict, jobs: list[dict], threshold: float = None) -> Tuple[List[dict], dict]:
        """
        Cascade Pipeline Recommendation (Module 5.0).
        
        Returns:
            Tuple of (recommended_jobs, evaluation_metrics)
        """
        if threshold is None:
            threshold = self.RECOMMEND_THRESHOLD
        
        if not jobs:
            return [], {}
        
        # Step 1: Content-Based Filter
        content_scores = self._compute_content_similarity(user_profile, jobs)
        content_mask = content_scores >= self.CONTENT_FILTER_THRESHOLD
        filtered_indices = np.where(content_mask)[0]
        filtered_jobs = [jobs[i] for i in filtered_indices]
        filtered_content = content_scores[filtered_indices]
        
        logger.info(f"  Content filter: {len(filtered_jobs)}/{len(jobs)} jobs passed (threshold: {self.CONTENT_FILTER_THRESHOLD})")
        
        if not filtered_jobs:
            logger.warning("No jobs passed content filter")
            return [], {}
        
        # Step 2: Knowledge-Based Scoring
        knowledge_scores = self._compute_knowledge_score(user_profile, filtered_jobs)
        
        # Step 3: Implicit Signals
        implicit_scores = self._compute_implicit_score(user_profile, filtered_jobs)
        
        # Step 4: Cascade Hybrid Score
        hybrid_scores = (
            self.CONTENT_WEIGHT * filtered_content +
            self.KNOWLEDGE_WEIGHT * knowledge_scores +
            self.IMPLICIT_WEIGHT * implicit_scores
        )
        
        logger.info(f"  Final hybrid score range: [{hybrid_scores.min():.3f}, {hybrid_scores.max():.3f}]")
        
        # Filter by threshold
        rec_mask = hybrid_scores >= threshold
        recommended_indices = np.where(rec_mask)[0]
        
        recommended = []
        for idx in recommended_indices:
            job = filtered_jobs[idx].copy()
            job['_recommendation_score'] = round(float(hybrid_scores[idx]), 3)
            job['_content_similarity'] = round(float(filtered_content[idx]), 3)
            job['_knowledge_score'] = round(float(knowledge_scores[idx]), 3)
            job['_implicit_score'] = round(float(implicit_scores[idx]), 3)
            recommended.append(job)
        
        # Sort by score
        recommended.sort(key=lambda x: x.get('_recommendation_score', 0), reverse=True)
        
        # Module 6.0: Evaluation Metrics
        metrics = self._compute_evaluation_metrics(recommended, jobs, user_profile, hybrid_scores)
        
        return recommended, metrics

    def _compute_evaluation_metrics(self, recommended: list[dict], all_jobs: list[dict], user_profile: dict, scores: np.ndarray) -> dict:
        """
        Module 6.0: Comprehensive Evaluation Metrics.
        """
        total = len(all_jobs)
        rec_count = len(recommended)
        
        if rec_count == 0:
            return {
                'total_jobs': total,
                'recommended': 0,
                'match_rate': 0.0,
                'precision_at_5': 0.0,
                'precision_at_10': 0.0,
                'diversity': 0.0,
                'coverage': 0.0,
                'serendipity': 0.0,
                'avg_score': 0.0,
                'max_score': 0.0,
                'threshold': self.RECOMMEND_THRESHOLD
            }
        
        # Precision@K (assuming top K are relevant if score > 0.5)
        k_values = [5, 10]
        precisions = {}
        for k in k_values:
            top_k = recommended[:min(k, rec_count)]
            relevant = sum(1 for j in top_k if j.get('_recommendation_score', 0) >= 0.50)
            precisions[f'precision_at_{k}'] = relevant / len(top_k) if top_k else 0.0
        
        # Diversity: Unique companies / total recommended
        companies = [j.get('company', j.get('company_detail', '')) for j in recommended]
        unique_companies = len(set(c for c in companies if c))
        diversity = unique_companies / rec_count if rec_count > 0 else 0.0
        
        # Coverage: % of unique job sources covered
        sources = set()
        for job in recommended:
            if job.get('job_id'):
                sources.add(job.get('job_id'))
        coverage = len(sources) / total if total > 0 else 0.0
        
        # Serendipity: Jobs that aren't obvious matches but scored well
        # (content low but knowledge/implicit high)
        serendipitous = 0
        for job in recommended:
            content = job.get('_content_similarity', 0)
            knowledge = job.get('_knowledge_score', 0)
            implicit = job.get('_implicit_score', 0)
            if content < 0.15 and (knowledge > 0.7 or implicit > 0.7):
                serendipitous += 1
        serendipity = serendipitous / rec_count if rec_count > 0 else 0.0
        
        scores_list = [j.get('_recommendation_score', 0) for j in recommended]
        
        return {
            'total_jobs': total,
            'recommended': rec_count,
            'match_rate': rec_count / total * 100,
            **precisions,
            'diversity': diversity,
            'coverage': coverage,
            'serendipity': serendipity,
            'avg_score': np.mean(scores_list),
            'max_score': max(scores_list),
            'min_score': min(scores_list),
            'threshold': self.RECOMMEND_THRESHOLD,
            'unique_companies': unique_companies
        }


def load_user_from_db(db_path: Path) -> dict:
    """Load latest user profile from SQLite."""
    if not db_path.exists():
        raise FileNotFoundError(f"Database not found: {db_path}")
    
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.execute("SELECT * FROM users ORDER BY created_at DESC LIMIT 1")
        row = cursor.fetchone()
    
    if not row:
        raise ValueError("No users found")
    
    return json.loads(row['parsed_resume'])


def load_all_jobs_from_postgres() -> list[dict]:
    """Load all scraped jobs directly from PostgreSQL."""
    try:
        import psycopg2
        import psycopg2.extras
        conn = psycopg2.connect(
            host='localhost', port='5432',
            dbname='jobai_db', user='jobai',
            password='865559f19591'
        )
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute("""
            SELECT job_id, source, job_title, company, location, salary,
                   job_url, description, has_easy_apply, posted_time,
                   workplace_type, job_type, company_logo, applicants,
                   is_promoted, hiring_team
            FROM scraped_jobs ORDER BY scraped_at DESC
        """)
        jobs = []
        for row in cur.fetchall():
            job = dict(row)
            # Ensure hiring_team is a list
            if isinstance(job.get('hiring_team'), str):
                try:
                    job['hiring_team'] = json.loads(job['hiring_team'])
                except (json.JSONDecodeError, TypeError):
                    job['hiring_team'] = []
            elif job.get('hiring_team') is None:
                job['hiring_team'] = []
            jobs.append(job)
        conn.close()
        logger.info(f"Loaded {len(jobs)} jobs from PostgreSQL")
        return jobs
    except Exception as e:
        logger.warning(f"Could not load jobs from PostgreSQL: {e}")
        return []


def load_all_jobs(scraped_dir: Path) -> list[dict]:
    """Load combined LinkedIn + Indeed jobs from JSON files (fallback)."""
    all_jobs = []
    seen_job_ids = set()
    
    if not scraped_dir.exists():
        return all_jobs
    
    for file in sorted(scraped_dir.glob("*.json")):
        if not (file.name.startswith("all_jobs_") or file.name.startswith("indeed_jobs_")):
            logger.info(f"Skipping individual file: {file.name}")
            continue
        
        try:
            with open(file, "r", encoding="utf-8") as f:
                jobs = json.load(f)
                if isinstance(jobs, list):
                    for job in jobs:
                        job_id = job.get('job_id')
                        if job_id and job_id not in seen_job_ids:
                            seen_job_ids.add(job_id)
                            all_jobs.append(job)
                    logger.info(f"Loaded {len(jobs)} jobs from {file.name}")
        except Exception as e:
            logger.warning(f"Error loading {file.name}: {e}")
    
    logger.info(f"Total unique jobs loaded: {len(all_jobs)}")
    return all_jobs


async def main():
    """Run advanced hybrid recommender."""
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent.parent))
    
    data_dir = Path(__file__).parent.parent.parent / "data"
    
    print("\n" + "="*70)
    print("ADVANCED HYBRID JOB RECOMMENDATION SYSTEM")
    print("Modules 1.0-6.0: Content + Knowledge + Implicit + Cascade + Evaluation")
    print("="*70)
    
    # Load user
    db_path = data_dir / "users.db"
    try:
        user_profile = load_user_from_db(db_path)
        print(f"\n✓ User: {user_profile.get('name', 'Unknown')}")
        print(f"✓ Role: {user_profile.get('role', 'Unknown')}")
        print(f"✓ Skills: {len(user_profile.get('skills', []))} detected")
        print(f"✓ Experience: {user_profile.get('experience', 'fresher')}")
    except (FileNotFoundError, ValueError) as e:
        print(f"\n✗ Error: {e}")
        print("Run: python app/utils/resume_parser.py <your_resume.pdf>")
        return
    
    # Load jobs — try PostgreSQL first, fall back to JSON files
    jobs = load_all_jobs_from_postgres()
    if not jobs:
        scraped_dir = data_dir / "scraped_jobs"
        jobs = load_all_jobs(scraped_dir)
    
    if not jobs:
        print("\n✗ No jobs found. Please scrape jobs first.")
        return
    
    print(f"\n✓ Loaded {len(jobs)} total jobs")
    
    # Run recommender
    user_location = user_profile.get('location', '')
    recommender = AdvancedHybridRecommender(user_location=user_location)
    recommended, metrics = recommender.recommend_jobs(user_profile, jobs)
    
    # Summary
    print("\n" + "="*70)
    print("RECOMMENDATION SUMMARY (Module 6.0: Comprehensive Evaluation)")
    print("="*70)
    print(f"Total jobs evaluated: {metrics['total_jobs']}")
    print(f"Recommended: {metrics['recommended']}")
    print(f"Match rate: {metrics['match_rate']:.1f}%")
    print(f"Precision@5: {metrics.get('precision_at_5', 0):.1%}")
    print(f"Precision@10: {metrics.get('precision_at_10', 0):.1%}")
    print(f"Diversity: {metrics['diversity']:.1%} ({metrics.get('unique_companies', 0)} unique companies)")
    print(f"Coverage: {metrics['coverage']:.1%}")
    print(f"Serendipity: {metrics['serendipity']:.1%}")
    print(f"Avg score: {metrics['avg_score']:.3f}")
    print(f"Max score: {metrics['max_score']:.3f}")
    print(f"Threshold: {metrics['threshold']:.2f}")
    print("="*70)
    
    # Save to PostgreSQL
    if recommended:
        try:
            import psycopg2
            conn = psycopg2.connect(
                host='localhost', port='5432',
                dbname='jobai_db', user='jobai',
                password='865559f19591'
            )
            cur = conn.cursor()

            # Clear old recommendations
            cur.execute("DELETE FROM recommendations")

            inserted = 0
            for job in recommended:
                job_id_str = str(job.get('job_id', ''))
                # Look up the internal UUID job id
                cur.execute("SELECT id FROM scraped_jobs WHERE job_id = %s AND source = %s",
                           (job_id_str, job.get('source', 'linkedin')))
                row = cur.fetchone()
                if row:
                    internal_job_id = row[0]
                    cur.execute("""
                        INSERT INTO recommendations
                        (job_id, recommendation_score, content_similarity, knowledge_score, implicit_score)
                        VALUES (%s, %s, %s, %s, %s)
                    """, (
                        internal_job_id,
                        job.get('_recommendation_score', 0),
                        job.get('_content_similarity', 0),
                        job.get('_knowledge_score', 0),
                        job.get('_implicit_score', 0)
                    ))
                    inserted += 1

            conn.commit()
            cur.close()
            conn.close()
            print(f"\n✓ Saved {inserted} recommendations to PostgreSQL")
        except Exception as e:
            print(f"\n✗ Error saving to PostgreSQL: {e}")

        # Also save JSON for backup
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = data_dir / f"recommended_jobs_{timestamp}.json"
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(recommended, f, indent=2, ensure_ascii=False)
        print(f"✓ Backup saved to: {output_path}")
        
        # Top recommendations
        print("\n" + "="*70)
        print("TOP RECOMMENDATIONS")
        print("="*70)
        for i, job in enumerate(recommended[:10], 1):
            title = job.get('job_title', job.get('job_title_detail', 'Unknown'))
            company = job.get('company', job.get('company_detail', 'Unknown'))
            location = job.get('location', job.get('location_detail', ''))
            score = job.get('_recommendation_score', 0)
            content = job.get('_content_similarity', 0)
            knowledge = job.get('_knowledge_score', 0)
            implicit = job.get('_implicit_score', 0)
            
            print(f"\n{i}. {title} [Score: {score:.3f}]")
            print(f"   Company: {company}")
            print(f"   Location: {location}")
            print(f"   Content: {content:.3f} | Knowledge: {knowledge:.3f} | Implicit: {implicit:.3f}")


if __name__ == "__main__":
    asyncio.run(main())
