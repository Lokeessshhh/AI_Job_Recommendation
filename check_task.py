import psycopg2
import sys

try:
    conn = psycopg2.connect(host='localhost', port='5432', dbname='jobai_db', user='jobai', password='865559f19591')
    cur = conn.cursor()

    cur.execute("SELECT task_id, status, message, LEFT(output, 1000) FROM task_logs WHERE task_type='scrape_linkedin' ORDER BY started_at DESC LIMIT 1")
    row = cur.fetchone()
    
    if row:
        with open('task_result.txt', 'w', encoding='utf-8') as f:
            f.write(f"Task: {row[0]}\n")
            f.write(f"Status: {row[1]}\n")
            f.write(f"Message: {row[2]}\n")
            f.write(f"Output:\n{row[3]}\n")
        
        cur.execute('SELECT COUNT(*) FROM scraped_jobs')
        count = cur.fetchone()[0]
        
        with open('task_result.txt', 'a', encoding='utf-8') as f:
            f.write(f"\nJobs in DB: {count}\n")
        
        print("DONE - check task_result.txt")
    else:
        print("No task found")
    
    cur.close()
    conn.close()
except Exception as e:
    print(f"ERROR: {e}", flush=True)
