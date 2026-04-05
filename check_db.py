import psycopg2
import json
import sys

print("Checking database...", flush=True)

try:
    conn = psycopg2.connect(
        host='localhost',
        port='5432',
        dbname='jobai_db',
        user='jobai',
        password='865559f19591'
    )
    print("Connected successfully", flush=True)
    
    cur = conn.cursor()
    
    # Check scraped_jobs
    cur.execute('SELECT COUNT(*) FROM scraped_jobs')
    total = cur.fetchone()[0]
    print(f"Total scraped jobs: {total}", flush=True)
    
    # Check by source
    cur.execute('SELECT source, COUNT(*) FROM scraped_jobs GROUP BY source')
    by_source = cur.fetchall()
    print("By source:", flush=True)
    for row in by_source:
        print(f"  {row[0]}: {row[1]}", flush=True)
    
    # Check recommendations
    cur.execute('SELECT COUNT(*) FROM recommendations')
    rec_count = cur.fetchone()[0]
    print(f"Total recommendations: {rec_count}", flush=True)
    
    # Sample jobs
    cur.execute('SELECT job_id, job_title, company, source FROM scraped_jobs LIMIT 5')
    samples = cur.fetchall()
    print(f"\nSample jobs:", flush=True)
    for s in samples:
        print(f"  - {s[2]} at {s[3]} ({s[1]})", flush=True)
    
    cur.close()
    conn.close()
    
except Exception as e:
    print(f"ERROR: {e}", flush=True)
    import traceback
    traceback.print_exc()
    sys.exit(1)
