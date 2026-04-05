# JobAI Pro — Schema & Architecture Fix

## What Changed

### 1. Database Schema — No More `raw_data` Dumping
**Before:** All scraped data dumped into a single `raw_data JSONB` column
**After:** Every field has its own proper column

| Column | Type | Purpose |
|---|---|---|
| `job_id` | VARCHAR(100) | Platform-specific job ID |
| `source` | VARCHAR(50) | `linkedin` or `indeed` |
| `job_title` | TEXT | Job title |
| `company` | TEXT | Company name |
| `location` | TEXT | Job location |
| `salary` | TEXT | Salary info |
| `job_url` | TEXT | Link to job posting |
| `description` | TEXT | Full job description |
| `has_easy_apply` | BOOLEAN | LinkedIn Easy Apply flag |
| `posted_time` | TEXT | e.g. "Reposted 7 hours ago" |
| `workplace_type` | TEXT | `On-site`, `Remote`, `Hybrid` |
| `job_type` | TEXT | `Full-time`, `Part-time`, `Contract`, `Internship` |
| `company_logo` | TEXT | Logo URL |
| `applicants` | TEXT | Applicant count |
| `is_promoted` | BOOLEAN | Whether job is promoted |
| `hiring_team` | JSONB | Array of hiring team members |
| `scraped_at` | TIMESTAMPTZ | When this job was scraped |

### 2. Docker Setup
```bash
# Start PostgreSQL
docker compose up -d

# Verify
docker compose ps
```

### 3. UI — No More HTML Leaking
**Before:** Raw HTML `st.markdown(..., unsafe_allow_html=True)` with user data
**After:** Native Streamlit components (`st.container(border=True)`, `st.markdown` with safe text)

### 4. Recommender — Writes to PostgreSQL
**Before:** Only wrote to JSON files, API couldn't read them
**After:** Writes to `recommendations` table + JSON backup

### 5. Scraper — Clean Column Writes
**Before:** `INSERT ... (raw_data) VALUES (json.dumps(all_data))`
**After:** `INSERT ... (posted_time, workplace_type, job_type, ...) VALUES (val1, val2, val3, ...)`

## Reset & Rebuild

```bash
# Option 1: Python reset script
python reset_db.py

# Option 2: Full Docker rebuild
docker compose down -v
docker compose up -d
```

## Files Changed

| File | Change |
|---|---|
| `init-db.sql` | New schema with proper columns |
| `docker-compose.yml` | PostgreSQL + init script mount |
| `app/api/models.py` | Updated SQLAlchemy model |
| `app/api/main.py` | Updated load functions, no raw_data |
| `app/scraper/linkedin_scraper_parallel.py` | Writes to proper columns |
| `app/scraper/indeed_scraper_parallel.py` | Writes to proper columns |
| `app/recommender/hybrid_recommender.py` | Reads from PG, writes to PG |
| `app_ui.py` | Native Streamlit components |
| `create_tables.py` | Updated for new schema |
| `reset_db.py` | **NEW** — cleanup + rebuild script |
