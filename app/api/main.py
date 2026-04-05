"""
Production FastAPI Backend - AI Job Recommendation System
- PostgreSQL with async SQLAlchemy
- Structured JSON logging with correlation IDs
- Background task management
- Health checks & monitoring
Run: uvicorn app.api.main:app --reload --port 8000
"""

import asyncio
import json
import logging
import os
import sqlite3
import subprocess
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, AsyncGenerator, Optional

from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field

# ──────────────────────────────────────────────────────────────────────────────
# LOGGING SETUP
# ──────────────────────────────────────────────────────────────────────────────
from app.api.logging_config import (
    get_logger,
    log_error,
    log_request,
    setup_logging,
)

setup_logging(level=logging.INFO)

logger = get_logger(__name__)

# ──────────────────────────────────────────────────────────────────────────────
# DATABASE
# ──────────────────────────────────────────────────────────────────────────────
from app.api.database import engine, get_db
from app.api.models import User, ScrapedJob, Recommendation, TaskLog

# ──────────────────────────────────────────────────────────────────────────────
# CONFIG
# ──────────────────────────────────────────────────────────────────────────────
class Settings:
    APP_NAME: str = os.getenv("APP_NAME", "JobAI Pro")
    APP_VERSION: str = os.getenv("APP_VERSION", "1.0.0")
    DEBUG: bool = os.getenv("DEBUG", "false").lower() == "true"
    DATABASE_URL: str = os.getenv("DATABASE_URL", "postgresql+asyncpg://jobai:jobai_secret@localhost:5432/jobai_db")
    BASE_DIR: Path = Path(__file__).parent.parent.parent
    DATA_DIR: Path = BASE_DIR / "data"
    SCRAPED_DIR: Path = DATA_DIR / "scraped_jobs"
    ALLOWED_ORIGINS: list[str] = os.getenv("ALLOWED_ORIGINS", "http://localhost:8502,http://localhost:3000").split(",")

    def __init__(self):
        # Load .env file if exists
        from dotenv import load_dotenv
        env_path = self.BASE_DIR / ".env"
        if env_path.exists():
            load_dotenv(env_path)
            # Reload DATABASE_URL after loading .env
            self.DATABASE_URL = os.getenv("DATABASE_URL", self.DATABASE_URL)
        
        self.DATA_DIR.mkdir(parents=True, exist_ok=True)
        self.SCRAPED_DIR.mkdir(parents=True, exist_ok=True)
        logger.info("Settings initialized", extra={"extra": {"app_name": self.APP_NAME, "version": self.APP_VERSION}})

settings = Settings()

# ──────────────────────────────────────────────────────────────────────────────
# SCHEMAS
# ──────────────────────────────────────────────────────────────────────────────
class TaskStatus(BaseModel):
    id: str
    type: str
    status: str
    progress: int
    message: str
    output: Optional[str] = None
    error: Optional[str] = None
    started_at: str
    completed_at: Optional[str] = None

class UserProfile(BaseModel):
    name: str
    email: str
    role: str
    experience: str
    skills: list[str]
    location: str
    search_queries: list[dict]

class AnalyticsResponse(BaseModel):
    total_scraped: int
    recommended: int
    easy_apply: int
    unique_companies: int
    avg_score: float
    top_companies: list[dict]

class ScraperOption(BaseModel):
    name: str
    label: str
    type: str  # select, text, number
    options: list[str] | None = None
    default: str | int
    required: bool = True

class PlatformOptions(BaseModel):
    platform: str
    label: str
    options: list[ScraperOption]

class HealthResponse(BaseModel):
    status: str
    version: str
    timestamp: str
    database: str
    tasks_running: int

# ──────────────────────────────────────────────────────────────────────────────
# TASK MANAGER
# ──────────────────────────────────────────────────────────────────────────────
class TaskManager:
    def __init__(self):
        self._tasks: dict[str, dict[str, Any]] = {}
        self._lock = asyncio.Lock()
        logger.info("TaskManager initialized")
    
    async def create_task(self, db: AsyncSession, task_type: str, script: str, args: list[str] | None = None) -> str:
        task_id = str(uuid.uuid4())[:8]
        
        # Save to PostgreSQL
        task_log = TaskLog(
            task_id=task_id,
            task_type=task_type,
            status="running",
            message="Starting task...",
        )
        db.add(task_log)
        await db.commit()
        
        self._tasks[task_id] = {
            "id": task_id,
            "type": task_type,
            "status": "running",
            "progress": 0,
            "message": "Starting task...",
            "output": "",
            "error": None,
            "started_at": datetime.now(timezone.utc).isoformat(),
            "completed_at": None,
        }
        
        logger.info(f"Task created: {task_type} ({task_id})")
        
        import threading
        def run_task():
            task_start_time = time.time()
            try:
                import sys
                # Use the same Python executable as the server (venv-safe)
                cmd = [sys.executable, script] + (args or [])
                task = self._tasks[task_id]
                output_lines = []

                # Force UTF-8 encoding for subprocess output (Windows cp1252 fix)
                import os
                env = os.environ.copy()
                env["PYTHONIOENCODING"] = "utf-8"

                proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=str(settings.BASE_DIR), env=env)

                # Track last DB persist time to avoid excessive writes
                last_persist_count = 0
                persist_interval = 5  # Persist to DB every 5 output lines

                for line in proc.stdout:
                    output_lines.append(line.strip())
                    if len(output_lines) > 100:
                        output_lines = output_lines[-100:]
                    task["output"] = "\n".join(output_lines[-50:])
                    task["message"] = line.strip()[:200]
                    task["progress"] = min(task["progress"] + 2, 95)

                    # Persist to DB periodically
                    last_persist_count += 1
                    if last_persist_count >= persist_interval:
                        try:
                            self._persist_task_to_db_sync(task_id, task)
                            last_persist_count = 0
                        except Exception:
                            pass  # Silent fail - will retry next interval

                proc.wait()
                duration_ms = (time.time() - task_start_time) * 1000

                # Parse structured stats from scraper output
                stats = None
                for line in output_lines:
                    if line.startswith("STATS_JSON:"):
                        try:
                            stats = json.loads(line[len("STATS_JSON:"):])
                        except json.JSONDecodeError:
                            pass
                        break

                if proc.returncode == 0:
                    task["status"] = "completed"
                    if stats:
                        task["stats"] = stats
                        task["message"] = (
                            f"{stats['new']} new jobs, "
                            f"{stats['duplicates']} duplicates skipped "
                            f"({stats['found']} found, {stats['db_saved']} saved to DB)"
                        )
                    else:
                        task["message"] = "Task completed successfully"
                else:
                    task["status"] = "failed"
                    full_output = "\n".join(output_lines[-20:]) if output_lines else "No output"
                    task["error"] = f"Exit code {proc.returncode}: {full_output}"
                    task["message"] = f"Failed with exit code {proc.returncode}"

                task["progress"] = 100
                task["completed_at"] = datetime.now(timezone.utc).isoformat()

                # Log scraping stats summary
                if stats and task_type == "scrape_linkedin":
                    logger.info(
                        f"Scraping summary: {stats['found']} found, "
                        f"{stats['new']} new ({stats['duplicates']} duplicates), "
                        f"{stats['db_saved']} saved to DB ({stats['db_failures']} DB failures)"
                    )

                # Final persist to DB
                try:
                    self._persist_task_to_db_sync(task_id, task)
                except Exception:
                    pass

                logger.info(f"Task completed: {task_type} ({task_id}) [{duration_ms:.0f}ms]")
            except Exception as e:
                task["status"] = "failed"
                task["error"] = str(e)
                task["progress"] = 100
                task["completed_at"] = datetime.now(timezone.utc).isoformat()
                log_error(e, task_id)
                # Persist failure to DB
                try:
                    self._persist_task_to_db_sync(task_id, task)
                except Exception:
                    pass

        t = threading.Thread(target=run_task, daemon=True)
        t.start()
        return task_id

    def _persist_task_to_db_sync(self, task_id: str, task: dict):
        """Persist task data to PostgreSQL using sync psycopg2 (safe for background threads)."""
        try:
            import psycopg2
            conn = psycopg2.connect(
                host='localhost',
                port='5432',
                dbname='jobai_db',
                user='jobai',
                password='865559f19591'
            )
            cur = conn.cursor()
            completed_at_val = None
            if task.get("completed_at"):
                from datetime import datetime as dt
                try:
                    completed_at_val = dt.fromisoformat(task["completed_at"])
                except (ValueError, TypeError):
                    completed_at_val = None

            cur.execute("""
                UPDATE task_logs
                SET output = %s, message = %s, status = %s, progress = %s,
                    error = %s, completed_at = %s
                WHERE task_id = %s
            """, (
                task.get("output", ""),
                task.get("message", ""),
                task.get("status", "running"),
                task.get("progress", 0),
                task.get("error"),
                completed_at_val,
                task_id
            ))
            conn.commit()
            cur.close()
            conn.close()
        except Exception:
            pass  # Silent fail - will retry next interval

    async def get_task(self, task_id: str) -> dict[str, Any] | None:
        return self._tasks.get(task_id)
    
    async def list_tasks(self, limit: int = 50) -> list[dict[str, Any]]:
        tasks = list(self._tasks.values())
        tasks.sort(key=lambda t: t["started_at"], reverse=True)
        return tasks[:limit]
    
    async def get_running_count(self) -> int:
        return sum(1 for t in self._tasks.values() if t["status"] == "running")

task_manager = TaskManager()

# ──────────────────────────────────────────────────────────────────────────────
# HELPERS - PostgreSQL Only
# ──────────────────────────────────────────────────────────────────────────────
async def load_user_from_db(db: AsyncSession) -> dict[str, Any] | None:
    """Load latest user profile from PostgreSQL."""
    result = await db.execute(select(User).order_by(User.created_at.desc()).limit(1))
    user = result.scalar_one_or_none()
    
    if user:
        return {
            "id": str(user.id),
            "name": user.name,
            "email": user.email,
            "parsed_resume": user.parsed_resume,
            "search_queries": user.search_queries,
        }
    return None


def load_latest_resume_file() -> dict:
    """Load the latest parsed resume from the data directory."""
    try:
        resume_files = sorted(settings.DATA_DIR.glob("resume_*.json"))
        if resume_files:
            latest = resume_files[-1]
            return json.loads(latest.read_text(encoding="utf-8"))
    except Exception as e:
        logger.warning(f"Failed to load resume: {e}")
    return {}


async def load_all_scraped_jobs(db: AsyncSession) -> list[dict[str, Any]]:
    """Load all scraped jobs from PostgreSQL."""
    result = await db.execute(select(ScrapedJob).order_by(ScrapedJob.scraped_at.desc()))
    jobs = result.scalars().all()
    return [
        {
            "id": str(job.id),
            "job_id": job.job_id,
            "source": job.source,
            "job_title": job.job_title,
            "company": job.company,
            "location": job.location,
            "salary": job.salary,
            "job_url": job.job_url,
            "has_easy_apply": job.has_easy_apply,
            "posted_time": job.posted_time or "",
            "workplace_type": job.workplace_type or "",
            "job_type": job.job_type or "",
            "company_logo": job.company_logo or "",
            "applicants": job.applicants or "",
            "is_promoted": job.is_promoted,
            "hiring_team": job.hiring_team or [],
        }
        for job in jobs
    ]


async def load_latest_recommendations(db: AsyncSession) -> list[dict[str, Any]]:
    """Load recommendations from PostgreSQL with joined job data."""
    result = await db.execute(
        select(Recommendation, ScrapedJob)
        .join(ScrapedJob, Recommendation.job_id == ScrapedJob.id)
        .order_by(Recommendation.recommendation_score.desc())
    )
    rows = result.all()
    if rows:
        return [
            {
                "id": str(job.id),
                "job_id": job.job_id,
                "source": job.source,
                "job_title": job.job_title,
                "company": job.company,
                "location": job.location,
                "salary": job.salary,
                "job_url": job.job_url,
                "has_easy_apply": job.has_easy_apply,
                "posted_time": job.posted_time or "",
                "workplace_type": job.workplace_type or "",
                "job_type": job.job_type or "",
                "company_logo": job.company_logo or "",
                "_recommendation_score": rec.recommendation_score,
                "_content_similarity": rec.content_similarity,
                "_knowledge_score": rec.knowledge_score,
                "_implicit_score": rec.implicit_score,
            }
            for rec, job in rows
        ]

    return []

# ──────────────────────────────────────────────────────────────────────────────
# LIFESPAN
# ──────────────────────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    startup_time = time.time()
    logger.info("=" * 60)
    logger.info(f"Starting {settings.APP_NAME} v{settings.APP_VERSION}")
    
    # Test database connection
    try:
        async with engine.begin() as conn:
            await conn.run_sync(lambda sync_conn: None)  # Just test connection
        logger.info("PostgreSQL connection successful")
    except Exception as e:
        logger.error(f"Database connection failed: {e}")
    
    startup_ms = (time.time() - startup_time) * 1000
    logger.info(f"Application ready in {startup_ms:.0f}ms")
    logger.info("=" * 60)
    
    yield
    
    logger.info("=" * 60)
    logger.info("Shutting down application")
    running = await task_manager.get_running_count()
    if running > 0:
        logger.warning(f"{running} tasks still running")
    await engine.dispose()
    logger.info("Application shutdown complete")
    logger.info("=" * 60)

# ──────────────────────────────────────────────────────────────────────────────
# APP INIT
# ──────────────────────────────────────────────────────────────────────────────
app = FastAPI(
    title=settings.APP_NAME,
    description="AI-powered job recommendation system backend",
    version=settings.APP_VERSION,
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ──────────────────────────────────────────────────────────────────────────────
# MIDDLEWARE
# ──────────────────────────────────────────────────────────────────────────────
@app.middleware("http")
async def log_requests(request: Request, call_next):
    start_time = time.time()
    correlation_id = request.headers.get("X-Correlation-ID", str(uuid.uuid4())[:8])
    
    try:
        response = await call_next(request)
        duration_ms = (time.time() - start_time) * 1000
        log_request(
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            duration_ms=duration_ms,
            correlation_id=correlation_id,
        )
        response.headers["X-Correlation-ID"] = correlation_id
        return response
    except Exception as e:
        duration_ms = (time.time() - start_time) * 1000
        log_error(e, correlation_id)
        log_request(request.method, request.url.path, 500, duration_ms, correlation_id)
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=500, content={"error": "Internal server error", "correlation_id": correlation_id})

# ──────────────────────────────────────────────────────────────────────────────
# ENDPOINTS
# ──────────────────────────────────────────────────────────────────────────────

@app.get("/", tags=["Health"])
async def root():
    return {"service": settings.APP_NAME, "version": settings.APP_VERSION, "status": "running", "docs": "/docs"}

@app.get("/api/scraper/options", tags=["Scraper"])
async def get_scraper_options():
    """Return platform-specific scraper options based on actual backend scripts."""
    resume_data = load_latest_resume_file()
    user_exp = resume_data.get("experience", "fresher") if resume_data else "fresher"

    return {
        "platforms": [
            {
                "platform": "linkedin",
                "label": "LinkedIn",
                "options": [
                    {
                        "name": "time_period",
                        "label": "Time Period",
                        "type": "select",
                        "options": ["past 24 hours", "past week", "past month", "anytime"],
                        "default": "past 24 hours"
                    },
                    {
                        "name": "location",
                        "label": "Location",
                        "type": "select",
                        "options": ["All India", "Mumbai", "Bengaluru", "Hyderabad", "Pune", "Chennai", "Delhi NCR"],
                        "default": "All India"
                    },
                    {
                        "name": "experience_level",
                        "label": "Experience Level",
                        "type": "select",
                        "options": [
                            "fresher",
                            "internship",
                            "entry",
                            "associate",
                            "mid",
                            "senior",
                            "all"
                        ],
                        "default": user_exp
                    },
                    {
                        "name": "max_pages",
                        "label": "Max Pages",
                        "type": "number",
                        "default": 1
                    }
                ]
            },
            {
                "platform": "indeed",
                "label": "Indeed",
                "options": [
                    {
                        "name": "time_period",
                        "label": "Time Period (days)",
                        "type": "select",
                        "options": ["1", "3", "7", "14"],
                        "default": "1"
                    },
                    {
                        "name": "location",
                        "label": "Location",
                        "type": "select",
                        "options": ["Mumbai", "Bengaluru", "Hyderabad", "Pune", "Chennai", "Delhi NCR", "All India"],
                        "default": "Mumbai"
                    },
                    {
                        "name": "radius",
                        "label": "Radius (km)",
                        "type": "select",
                        "options": ["10", "25", "50", "100"],
                        "default": "50"
                    },
                    {
                        "name": "max_pages",
                        "label": "Max Pages",
                        "type": "number",
                        "default": 1
                    }
                ]
            }
        ]
    }

@app.get("/health", response_model=HealthResponse, tags=["Health"])
async def health_check():
    db_status = "healthy"
    try:
        async with engine.begin() as conn:
            await conn.execute(select(1))
    except Exception:
        db_status = "error"
    
    running = await task_manager.get_running_count()
    return HealthResponse(
        status="healthy" if db_status == "healthy" else "degraded",
        version=settings.APP_VERSION,
        timestamp=datetime.now(timezone.utc).isoformat(),
        database=db_status,
        tasks_running=running,
    )

# ── AUTH ─────────────────────────────────────────────────────────────────────
@app.post("/api/auth/linkedin", tags=["Authentication"])
async def auth_linkedin(db: AsyncSession = Depends(get_db)):
    task_id = await task_manager.create_task(db, "auth_linkedin", str(settings.BASE_DIR / "authenticate.py"))
    return {"task_id": task_id, "message": "LinkedIn authentication started", "status_url": f"/api/tasks/{task_id}"}

@app.post("/api/auth/indeed", tags=["Authentication"])
async def auth_indeed(db: AsyncSession = Depends(get_db)):
    task_id = await task_manager.create_task(db, "auth_indeed", str(settings.BASE_DIR / "authenticate.py"))
    return {"task_id": task_id, "message": "Indeed authentication started", "status_url": f"/api/tasks/{task_id}"}

@app.get("/api/auth/status", tags=["Authentication"])
async def get_auth_status():
    """Check session status for both platforms."""
    li_session = settings.DATA_DIR / "linkedin_session.json"
    in_session = settings.DATA_DIR / "indeed_session.json"

    linkedin_active = False
    indeed_active = False

    if li_session.exists():
        try:
            import json
            data = json.loads(li_session.read_text(encoding="utf-8"))
            linkedin_active = bool(data.get("cookies"))
        except Exception:
            linkedin_active = False

    if in_session.exists():
        try:
            import json
            data = json.loads(in_session.read_text(encoding="utf-8"))
            indeed_active = bool(data.get("cookies"))
        except Exception:
            indeed_active = False

    return {
        "linkedin": {"active": linkedin_active, "file": str(li_session)},
        "indeed": {"active": indeed_active, "file": str(in_session)}
    }

# ── RESUME ───────────────────────────────────────────────────────────────────
@app.post("/api/resume/parse", tags=["Resume"])
async def parse_resume(file: UploadFile = File(...), db: AsyncSession = Depends(get_db)):
    if not file.filename or not file.filename.lower().endswith((".pdf", ".docx", ".doc")):
        raise HTTPException(400, "Only PDF and DOCX files are allowed")
    
    tmp_path = settings.DATA_DIR / f"_upload_{file.filename}"
    tmp_path.write_bytes(await file.read())
    
    task_id = await task_manager.create_task(
        db, "parse_resume", str(settings.BASE_DIR / "app/utils/resume_parser.py"), args=[str(tmp_path)]
    )
    return {"task_id": task_id, "message": "Resume parsing started", "status_url": f"/api/tasks/{task_id}"}

@app.get("/api/user/profile", response_model=UserProfile, tags=["Resume"])
async def get_user_profile(db: AsyncSession = Depends(get_db)):
    user = await load_user_from_db(db)
    if not user:
        raise HTTPException(404, "No user profile found")
    profile = user.get("parsed_resume", {})
    return UserProfile(
        name=profile.get("name", ""),
        email=profile.get("email", ""),
        role=profile.get("role", ""),
        experience=profile.get("experience", ""),
        skills=profile.get("skills", []),
        location=profile.get("location", ""),
        search_queries=user.get("search_queries", []),
    )

# ── JOBS ─────────────────────────────────────────────────────────────────────
@app.post("/api/jobs/linkedin", tags=["Jobs"])
async def scrape_linkedin(
    body: dict = {},
    db: AsyncSession = Depends(get_db)
):
    """Start LinkedIn scraping with filters."""
    time_period = body.get("time_period", "past 24 hours")
    location = body.get("location", "All India")
    experience_level = body.get("experience_level")
    max_pages = body.get("max_pages", 1)
    queries = body.get("queries")

    # Use resume queries if provided, otherwise default
    if not queries:
        queries = '[{"role":"AI Engineer"},{"role":"ML Engineer"},{"role":"Python Developer"}]'

    # Auto-detect experience level from resume if not specified
    if not experience_level:
        resume_data = load_latest_resume_file()
        experience_level = resume_data.get("experience", "fresher") if resume_data else "fresher"

    task_id = await task_manager.create_task(
        db, "scrape_linkedin",
        str(settings.BASE_DIR / "app/scraper/linkedin_scraper_parallel.py"),
        args=["--queries", queries, "--time-period", time_period, "--location", location,
              "--experience-level", experience_level, "--max-pages", str(max_pages)]
    )
    return {"task_id": task_id, "message": f"LinkedIn scraping started ({experience_level} level)", "status_url": f"/api/tasks/{task_id}"}

@app.post("/api/jobs/indeed", tags=["Jobs"])
async def scrape_indeed(
    time_period: str = "1",
    location: str = "Mumbai%2C+Maharashtra",
    max_pages: int = 1,
    queries: str = None,
    db: AsyncSession = Depends(get_db)
):
    """Start Indeed scraping with filters."""
    # Use resume queries if provided, otherwise default
    if not queries:
        queries = '[{"role":"AI Engineer"},{"role":"ML Engineer"},{"role":"Python Developer"}]'
    task_id = await task_manager.create_task(
        db, "scrape_indeed",
        str(settings.BASE_DIR / "app/scraper/indeed_scraper_parallel.py"),
        args=["--queries", queries, "--time-period", time_period, "--location", location, "--max-pages", str(max_pages)]
    )
    return {"task_id": task_id, "message": "Indeed scraping started", "status_url": f"/api/tasks/{task_id}"}

@app.post("/api/jobs/{platform}", tags=["Jobs"])
async def scrape_jobs(
    platform: str,
    filters: dict = None,
    db: AsyncSession = Depends(get_db)
):
    """Generic job scraper endpoint for any platform."""
    if platform not in ["linkedin", "indeed"]:
        raise HTTPException(404, f"Platform '{platform}' not supported yet")

    filters = filters or {}
    time_period = filters.get("time_period", "past 24 hours" if platform == "linkedin" else "1")
    location = filters.get("location", "All India" if platform == "linkedin" else "Mumbai")
    max_pages = filters.get("max_pages", 1)
    queries = filters.get("queries")

    # Map location for Indeed
    if platform == "indeed":
        loc_map = {
            "All India": "",
            "Mumbai": "Mumbai%2C+Maharashtra",
            "Bengaluru": "Bengaluru%2C+Karnataka",
            "Bangalore": "Bengaluru%2C+Karnataka",
            "Hyderabad": "Hyderabad%2C+Telangana",
            "Pune": "Pune%2C+Maharashtra",
            "Chennai": "Chennai%2C+Tamil+Nadu",
            "Delhi NCR": "Delhi",
            "Delhi": "Delhi"
        }
        location = loc_map.get(location, location)
        radius = filters.get("radius", "50")

    # Use resume queries if provided, otherwise default
    if not queries:
        queries = '[{"role":"AI Engineer"},{"role":"ML Engineer"},{"role":"Python Developer"}]'
    scraper_script = str(settings.BASE_DIR / f"app/scraper/{platform}_scraper_parallel.py")

    # Build args based on platform
    args = [
        "--queries", queries,
        "--time-period", str(time_period),
        "--location", location,
        "--max-pages", str(max_pages)
    ]

    if platform == "indeed":
        args.extend(["--radius", str(radius)])

    task_id = await task_manager.create_task(
        db, f"scrape_{platform}",
        scraper_script,
        args=args
    )
    return {"task_id": task_id, "message": f"{platform.title()} scraping started", "status_url": f"/api/tasks/{task_id}"}

@app.get("/api/jobs/scraped", tags=["Jobs"])
async def get_scraped_jobs(limit: int = 100, offset: int = 0, db: AsyncSession = Depends(get_db)):
    all_jobs = await load_all_scraped_jobs(db)
    total = len(all_jobs)
    jobs = all_jobs[offset : offset + limit]
    return {"count": len(jobs), "total": total, "offset": offset, "limit": limit, "has_more": offset + limit < total, "jobs": jobs}

@app.get("/api/jobs/scraped/count", tags=["Jobs"])
async def get_scraped_jobs_count(db: AsyncSession = Depends(get_db)):
    """Get count of scraped jobs without fetching all job data."""
    from sqlalchemy import func
    result = await db.execute(select(func.count(ScrapedJob.id)))
    total = result.scalar() or 0
    
    # Also get count by source
    result_source = await db.execute(
        select(ScrapedJob.source, func.count(ScrapedJob.id))
        .group_by(ScrapedJob.source)
    )
    by_source = {row[0]: row[1] for row in result_source.all()}
    
    logger.info(f"Scraped jobs count: {total} total, {by_source}")
    return {"total": total, "by_source": by_source}

# ── RECOMMENDATIONS ──────────────────────────────────────────────────────────
@app.post("/api/recommendations/refresh", tags=["Recommendations"])
async def refresh_recommendations(db: AsyncSession = Depends(get_db)):
    task_id = await task_manager.create_task(db, "recommendations", str(settings.BASE_DIR / "app/recommender/hybrid_recommender.py"))
    return {"task_id": task_id, "message": "Recommendation engine started", "status_url": f"/api/tasks/{task_id}"}

@app.get("/api/recommendations", tags=["Recommendations"])
async def get_recommendations(min_score: float = 0.30, limit: int = 50, db: AsyncSession = Depends(get_db)):
    recs = await load_latest_recommendations(db)
    filtered = [j for j in recs if j.get("_recommendation_score", 0) >= min_score]
    filtered.sort(key=lambda x: x.get("_recommendation_score", 0), reverse=True)
    return {"count": len(filtered[:limit]), "total_matching": len(filtered), "jobs": filtered[:limit]}

# ── ANALYTICS ────────────────────────────────────────────────────────────────
@app.get("/api/analytics", response_model=AnalyticsResponse, tags=["Analytics"])
async def get_analytics(db: AsyncSession = Depends(get_db)):
    jobs = await load_all_scraped_jobs(db)
    recs = await load_latest_recommendations(db)
    
    co_counter = {}
    for j in recs:
        co = j.get("company", j.get("company_detail", "Unknown"))
        co_counter[co] = co_counter.get(co, 0) + 1
    top_companies = sorted(co_counter.items(), key=lambda x: x[1], reverse=True)[:10]
    
    scores = [j.get("_recommendation_score", 0) for j in recs]
    score_avg = sum(scores) / len(scores) if scores else 0.0
    ea_count = sum(1 for j in jobs if j.get("has_easy_apply", False))
    
    return AnalyticsResponse(
        total_scraped=len(jobs),
        recommended=len(recs),
        easy_apply=ea_count,
        unique_companies=len(set(j.get("company", "") for j in recs if j)),
        avg_score=round(score_avg, 3),
        top_companies=[{"company": co, "count": cnt} for co, cnt in top_companies],
    )

# ── TASKS ────────────────────────────────────────────────────────────────────
@app.get("/api/tasks/{task_id}", tags=["Tasks"])
async def get_task_status(task_id: str, db: AsyncSession = Depends(get_db)):
    # Try in-memory first
    task = await task_manager.get_task(task_id)
    if task:
        return task
    
    # Fallback: read from DB if server reloaded
    try:
        from app.api.models import TaskLog
        from sqlalchemy import select as sel
        result = await db.execute(sel(TaskLog).where(TaskLog.task_id == task_id))
        task_log = result.scalar_one_or_none()
        if task_log:
            return {
                "id": task_log.task_id,
                "type": task_log.task_type,
                "status": task_log.status,
                "progress": task_log.progress,
                "message": task_log.message or "",
                "output": task_log.output or "",
                "error": task_log.error,
                "started_at": task_log.started_at.isoformat() if task_log.started_at else "",
                "completed_at": task_log.completed_at.isoformat() if task_log.completed_at else None,
            }
    except:
        pass
    
    raise HTTPException(404, "Task not found")

@app.get("/api/tasks", tags=["Tasks"])
async def list_tasks(limit: int = 20):
    return await task_manager.list_tasks(limit=limit)
