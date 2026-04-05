import psycopg2
import sys

print("Starting table creation...", flush=True)

try:
    conn = psycopg2.connect(
        host='localhost',
        port='5432',
        dbname='jobai_db',
        user='jobai',
        password='865559f19591'
    )
    conn.autocommit = True
    print("Connected to DB", flush=True)

    cur = conn.cursor()

    # Enable extension
    try:
        cur.execute('CREATE EXTENSION IF NOT EXISTS "uuid-ossp"')
        print("Extension enabled", flush=True)
    except Exception as e:
        print(f"Extension warning: {e}", flush=True)

    # Drop old tables if they have the old schema
    cur.execute("""
        SELECT column_name FROM information_schema.columns
        WHERE table_name = 'scraped_jobs' AND column_name = 'raw_data'
    """)
    if cur.fetchone():
        print("Detected old schema with raw_data — dropping tables for rebuild...", flush=True)
        cur.execute("DROP TABLE IF EXISTS recommendations CASCADE")
        cur.execute("DROP TABLE IF EXISTS scraped_jobs CASCADE")
        cur.execute("DROP TABLE IF EXISTS task_logs CASCADE")
        cur.execute("DROP TABLE IF EXISTS users CASCADE")

    # Create tables with new schema
    tables_sql = """
    CREATE TABLE IF NOT EXISTS users (
        id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
        name VARCHAR(255) NOT NULL,
        email VARCHAR(255) UNIQUE NOT NULL,
        phone VARCHAR(50),
        parsed_resume JSONB NOT NULL,
        search_queries JSONB NOT NULL,
        created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS scraped_jobs (
        id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
        job_id VARCHAR(100) NOT NULL,
        source VARCHAR(50) NOT NULL,
        job_title TEXT NOT NULL,
        company TEXT,
        location TEXT,
        salary TEXT,
        job_url TEXT,
        description TEXT,
        has_easy_apply BOOLEAN DEFAULT FALSE,
        posted_time TEXT,
        workplace_type TEXT,
        job_type TEXT,
        company_logo TEXT,
        applicants TEXT,
        is_promoted BOOLEAN DEFAULT FALSE,
        hiring_team JSONB,
        scraped_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT unique_job UNIQUE (job_id, source)
    );

    CREATE TABLE IF NOT EXISTS recommendations (
        id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
        job_id UUID NOT NULL REFERENCES scraped_jobs(id) ON DELETE CASCADE,
        user_id UUID REFERENCES users(id) ON DELETE SET NULL,
        recommendation_score FLOAT NOT NULL,
        content_similarity FLOAT,
        knowledge_score FLOAT,
        implicit_score FLOAT,
        recommended_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS task_logs (
        id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
        task_id VARCHAR(20) UNIQUE NOT NULL,
        task_type VARCHAR(100) NOT NULL,
        status VARCHAR(20) NOT NULL DEFAULT 'running',
        progress INTEGER NOT NULL DEFAULT 0,
        message TEXT,
        output TEXT,
        error TEXT,
        started_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
        completed_at TIMESTAMPTZ
    );

    CREATE INDEX IF NOT EXISTS idx_jobs_job_id ON scraped_jobs(job_id, source);
    CREATE INDEX IF NOT EXISTS idx_jobs_source ON scraped_jobs(source);
    CREATE INDEX IF NOT EXISTS idx_jobs_company ON scraped_jobs(company);
    CREATE INDEX IF NOT EXISTS idx_jobs_posted ON scraped_jobs(posted_time);
    CREATE INDEX IF NOT EXISTS idx_jobs_scraped_at ON scraped_jobs(scraped_at DESC);
    CREATE INDEX IF NOT EXISTS idx_recs_job_id ON recommendations(job_id);
    CREATE INDEX IF NOT EXISTS idx_recs_user_id ON recommendations(user_id);
    CREATE INDEX IF NOT EXISTS idx_recs_score ON recommendations(recommendation_score DESC);
    CREATE INDEX IF NOT EXISTS idx_tasks_task_id ON task_logs(task_id);
    """

    cur.execute(tables_sql)
    conn.commit()
    print("All tables created successfully", flush=True)

    # Verify
    cur.execute("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename")
    tables = [r[0] for r in cur.fetchall()]
    print(f"Tables: {tables}", flush=True)

    cur.close()
    conn.close()
    print("SUCCESS", flush=True)

except Exception as e:
    print(f"ERROR: {e}", flush=True)
    import traceback
    traceback.print_exc()
    sys.exit(1)
