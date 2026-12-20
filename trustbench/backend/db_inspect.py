import sqlite3
import sys
sys.path.insert(0, r'C:\Users\OMEN\Downloads\M.Tech files\Github Repos\TrustBench\trustbench\backend')

conn = sqlite3.connect('trustbench_experiments.db')
cursor = conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
tables = [row[0] for row in cursor.fetchall()]
print("Tables:", tables)

for table in tables:
    cursor = conn.execute(f"PRAGMA table_info({table})")
    columns = cursor.fetchall()
    print(f"\n{table} columns:")
    for col in columns:
        print(f"  {col}")
    
    cursor = conn.execute(f"SELECT * FROM {table} LIMIT 5")
    rows = cursor.fetchall()
    print(f"  Sample rows from {table}:")
    for row in rows:
        print(f"    {row}")

conn.close()