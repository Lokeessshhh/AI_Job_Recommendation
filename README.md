# 🤖 JobAI Pro — AI-Powered Job Recommendation System

> **Resume-driven job scraping + hybrid AI recommendations** — Parse your resume, auto-scrape jobs from LinkedIn & Indeed, and get AI-ranked recommendations tailored to your profile.

---

## ✨ Features

### 🔐 Authentication
- **LinkedIn & Indeed session management** — Login once, scrape anytime
- **Session persistence** — Chrome profile-based auth, no credential storage
- **Real-time status dashboard** — See which platforms are connected

### 📄 Resume Parser
- **AI-powered extraction** — Uses Groq LLM to parse PDF/DOCX resumes
- **Structured profile** — Name, role, skills, experience, projects, education
- **Auto-generated search queries** — AI creates personalized job search queries from your resume
- **Experience detection** — Auto-calculates years of experience and maps to LinkedIn filters

### 🔍 Job Scraping
- **Multi-platform** — LinkedIn & Indeed with parallel tab scraping
- **Full detail extraction** — Job title, company, location, salary, workplace type, hiring team
- **Experience-level filtering** — Auto-filters based on your resume (Fresher/Entry/Mid/Senior)
- **Deduplication** — PostgreSQL `ON CONFLICT` prevents duplicate jobs
- **Live progress tracking** — Real-time job count during scraping

### 🎯 Hybrid Recommendations
- **Content-Based Filtering** — TF-IDF cosine similarity between resume and job descriptions
- **Knowledge-Based Filtering** — Skill matching, role relevance, experience alignment
- **Implicit Feedback** — Salary fit, location match, easy-apply preference
- **Cascade Pipeline** — Content filter → Knowledge scoring → Implicit signals → Hybrid ranking
- **Evaluation Metrics** — Precision@K, Diversity, Coverage, Serendipity

### 📊 Analytics
- Pipeline metrics (total scraped, recommended, easy apply, avg score)
- Top companies hiring for your profile
- Job distribution by source and workplace type

### 🖥️ Production-Grade Architecture
| Layer | Technology |
|---|---|
| **Backend** | FastAPI (async) + PostgreSQL + SQLAlchemy |
| **Frontend** | Streamlit (native components, zero HTML leaking) |
| **Database** | PostgreSQL 16 with proper schema (no JSON dumping) |
| **AI** | Groq LLM (Llama 3.1) for resume parsing & query generation |
| **Scraping** | Playwright async browser automation |
| **Deployment** | Docker Compose for PostgreSQL |

---

## 📁 Project Structure

```
ai-job-recommendation/
├── app/
│   ├── api/                    # FastAPI backend
│   │   ├── main.py             # API routes, task manager, lifespan
│   │   ├── models.py           # SQLAlchemy models
│   │   └── database.py         # Async engine setup
│   ├── auth/                   # Authentication modules
│   │   ├── linkedin_auth.py    # LinkedIn session manager
│   │   └── indeed_auth.py      # Indeed session manager
│   ├── recommender/            # Recommendation engine
│   │   ├── hybrid_recommender.py  # Advanced hybrid pipeline
│   │   └── job_recommender.py     # Simple AI matcher
│   ├── scraper/                # Job scraping modules
│   │   ├── linkedin_scraper_parallel.py  # Parallel LinkedIn scraper
│   │   ├── indeed_scraper_parallel.py    # Parallel Indeed scraper
│   │   └── ...
│   └── utils/                  # Utilities
│       ├── resume_parser.py    # AI resume parser
│       └── job_query_generator.py  # Auto query generation
├── data/                       # Runtime data (gitignored)
├── docker-compose.yml          # PostgreSQL container
├── init-db.sql                 # Database schema
├── create_tables.py            # Standalone table creator
├── reset_db.py                 # Full DB reset script
├── authenticate.py             # Auth orchestrator
├── app_ui.py                   # Streamlit frontend
├── .env                        # Environment variables (gitignored)
├── .env.example                # Template for .env
└── requirements.txt            # Python dependencies
```

---

## 🚀 Quick Start

### Prerequisites
- **Python 3.12+**
- **Docker & Docker Compose** (for PostgreSQL)
- **Google Chrome** installed
- **Groq API key** ([Get one free](https://console.groq.com/keys))

### 1. Clone & Setup

```bash
git clone https://github.com/Lokeessshhh/AI_Job_Recommendation.git
cd AI_Job_Recommendation

# Create virtual environment
python -m venv .venv
.venv\Scripts\activate   # Windows
# source .venv/bin/activate  # Linux/Mac

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure Environment

```bash
# Copy and edit .env
cp .env.example .env
# Edit .env and add your GROQ_API_KEY
```

```env
GROQ_API_KEY=your_groq_api_key_here
DB_HOST=localhost
DB_PORT=5432
DB_NAME=jobai_db
DB_USER=jobai
DB_PASSWORD=your_secure_password
```

### 3. Start PostgreSQL

```bash
docker compose up -d
```

### 4. Initialize Database

```bash
python create_tables.py
```

### 5. Run the App

```bash
# Terminal 1 — Backend API
uvicorn app.api.main:app --reload --port 8000

# Terminal 2 — Frontend UI
streamlit run app_ui.py
```

Open **http://localhost:8501** in your browser.

---

## 📖 Usage Guide

### Step 1: Authenticate (Auth Tab)
1. Go to **Auth** tab
2. Click **🔑 Login to LinkedIn** — Chrome opens, log in manually
3. Click **🔑 Login to Indeed** — Same process
4. Status shows ✅ when sessions are saved

### Step 2: Parse Resume (Resume Tab)
1. Upload your resume (PDF or DOCX)
2. AI extracts: name, role, skills, experience, projects, education
3. Auto-generates personalized search queries
4. Profile displays with all detected fields

### Step 3: Scrape Jobs (Scraper Tab)
1. Select **LinkedIn** or **Indeed**
2. Configure filters:
   - **Time Period** — Past 24 hours / week / month
   - **Location** — All India / Mumbai / Bengaluru / etc.
   - **Experience Level** — Auto-detected from resume (fresher → Internship + Entry)
   - **Max Pages** — Jobs per query
3. Click **▶ Start Scraping** — Jobs stream in live

### Step 4: Get Recommendations (Recommendations Tab)
1. Click **🔄 Refresh Recommendations**
2. AI evaluates all scraped jobs against your profile
3. Jobs ranked by hybrid score (Content + Knowledge + Implicit)
4. Filter by minimum score and Easy Apply

### Step 5: View Analytics (Analytics Tab)
- Total jobs scraped, recommended, easy apply count
- Average recommendation score
- Top companies hiring for your profile

---

## 🗄️ Database Schema

```sql
scraped_jobs
├── id (UUID)
├── job_id, source          -- Platform-specific ID
├── job_title, company, location, salary
├── job_url, description, has_easy_apply
├── posted_time             -- "Reposted 7 hours ago"
├── workplace_type          -- On-site / Remote / Hybrid
├── job_type                -- Full-time / Contract / Internship
├── company_logo, applicants, is_promoted
├── hiring_team (JSONB)     -- Array of hiring managers
└── scraped_at

recommendations
├── job_id → scraped_jobs
├── recommendation_score
├── content_similarity      -- TF-IDF match
├── knowledge_score         -- Skill/experience match
├── implicit_score          -- Salary, location, Easy Apply
└── recommended_at

users
├── name, email, phone
├── parsed_resume (JSONB)
├── search_queries (JSONB)
└── created_at, updated_at

task_logs
├── task_id, task_type, status
├── progress, message, output, error
└── started_at, completed_at
```

---

## 🔧 Advanced Configuration

### Resume Parser
- Uses **Groq Llama 3.1** for AI extraction
- Supports **PDF** (PyPDF2) and **DOCX** (python-docx)
- Extracts embedded links (LinkedIn, GitHub, portfolio)
- Auto-generates 3 personalized search queries

### Recommender Pipeline
```
User Resume → TF-IDF Vectorization
                    ↓
Job Descriptions → Cosine Similarity → Content Score (0-1)
                    ↓
Skills Matching → Knowledge Score (0-1)
                    ↓
Implicit Signals → Salary, Location, Easy Apply → Implicit Score (0-1)
                    ↓
Weighted Hybrid Score → Threshold Filter (0.35) → Ranked Recommendations
```

### Scraper Architecture
- **Parallel tabs** — 3 queries scraped simultaneously in separate Chrome tabs
- **Smart scrolling** — Auto-scrolls to load all jobs, stops when no new jobs
- **Detail panel** — Clicks each job to extract full description + hiring team
- **Immediate DB save** — Each job saved to PostgreSQL as it's scraped

---

## 🐛 Troubleshooting

| Issue | Solution |
|---|---|
| `ModuleNotFoundError` | Run `pip install -r requirements.txt` in `.venv` |
| `Database connection failed` | Run `docker compose up -d` and check `docker compose ps` |
| `GROQ_API_KEY not set` | Create `.env` file with your Groq API key |
| LinkedIn session expired | Re-authenticate from Auth tab |
| No jobs scraped | Check Chrome installation, try different time period |
| Recommendations empty | Click **🔄 Refresh** after scraping jobs |
| HTML leaking in UI | Restart Streamlit after code changes |

### Full Reset

```bash
# Python reset script (drops DB tables + cleans JSON files)
python reset_db.py

# Or full Docker rebuild
docker compose down -v
docker compose up -d
python create_tables.py
```

---

## 📄 License

This project is for **personal/educational use**. Scraping may violate platform Terms of Service — use responsibly and at your own risk.

---

## 🙏 Credits

- **FastAPI** — Backend framework
- **Streamlit** — Frontend UI
- **PostgreSQL** — Database
- **Playwright** — Browser automation
- **Groq** — AI inference engine
- **scikit-learn** — TF-IDF vectorization

---

<div align="center">
  <strong>Built with ❤️ by Lokesh Lohar</strong>
</div>
