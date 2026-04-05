"""
Clean up old data and rebuild database from scratch.
Run: python reset_db.py
"""
import os
import glob
from pathlib import Path

BASE = Path(__file__).parent

print("=" * 60)
print("JOB AI PRO — Database Reset")
print("=" * 60)

# 1. Delete old JSON job files
print("\n[1/4] Cleaning old JSON job files...")
dirs_to_clean = [
    BASE / "data" / "scraped_jobs",
    BASE / "data" / "scraped_jobs_test4",
]
for d in dirs_to_clean:
    if d.exists():
        count = 0
        for f in d.glob("*.json"):
            f.unlink()
            count += 1
        print(f"  Deleted {count} files from {d.name}")

# 2. Delete old recommendation JSON files
print("\n[2/4] Cleaning old recommendation files...")
rec_files = list(BASE.glob("data/recommended_jobs_*.json"))
for f in rec_files:
    f.unlink()
print(f"  Deleted {len(rec_files)} recommendation files")

# 3. Delete old resume files
print("\n[3/4] Cleaning old resume files...")
resume_files = list(BASE.glob("data/resume_*.json"))
for f in resume_files:
    f.unlink()
print(f"  Deleted {len(resume_files)} resume files")

# 4. Drop and recreate PostgreSQL tables
print("\n[4/4] Rebuilding PostgreSQL tables...")
try:
    import psycopg2
    conn = psycopg2.connect(
        host='localhost', port='5432',
        dbname='jobai_db', user='jobai',
        password='865559f19591'
    )
    conn.autocommit = True
    cur = conn.cursor()

    # Drop in reverse dependency order
    cur.execute("DROP TABLE IF EXISTS recommendations CASCADE")
    cur.execute("DROP TABLE IF EXISTS scraped_jobs CASCADE")
    cur.execute("DROP TABLE IF EXISTS task_logs CASCADE")
    cur.execute("DROP TABLE IF EXISTS users CASCADE")
    print("  Dropped old tables")

    # Recreate from init-db.sql
    init_sql = (BASE / "init-db.sql").read_text(encoding="utf-8")
    cur.execute(init_sql)
    print("  Created new tables from init-db.sql")

    cur.close()
    conn.close()
    print("  ✓ Database rebuilt successfully")
except Exception as e:
    print(f"  ✗ Database error: {e}")
    print("  Run: docker compose down -v && docker compose up -d")

print("\n" + "=" * 60)
print("✓ Cleanup complete. Restart backend and frontend.")
print("=" * 60)
