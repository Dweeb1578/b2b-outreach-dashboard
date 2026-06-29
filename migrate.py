"""One-time migration: SQLite outreach.db → Supabase"""
import os
import sqlite3
import json
from pathlib import Path
from urllib.request import Request, urlopen

SUPABASE_URL = os.environ["SUPABASE_URL"]
SUPABASE_KEY = os.environ["SUPABASE_KEY"]
DB_PATH = Path(__file__).parent / "outreach.db"

conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row
rows = conn.execute("SELECT * FROM contacts").fetchall()
print(f"Found {len(rows)} contacts in SQLite")

records = []
for r in rows:
    records.append({
        "name":       r["name"],
        "role":       r["role"],
        "company":    r["company"],
        "stage":      r["stage"] or "",
        "linkedin":   r["linkedin"] or "",
        "status":     r["status"] or "prospect",
        "notes":      r["notes"] or "",
        "created_at": r["created_at"],
        "updated_at": r["updated_at"],
    })

# Insert in batches of 50
BATCH = 50
for i in range(0, len(records), BATCH):
    batch = records[i:i+BATCH]
    req = Request(
        f"{SUPABASE_URL}/rest/v1/contacts",
        data=json.dumps(batch).encode(),
        headers={
            "apikey": SUPABASE_KEY,
            "Authorization": f"Bearer {SUPABASE_KEY}",
            "Content-Type": "application/json",
            "Prefer": "return=minimal",
        },
        method="POST",
    )
    with urlopen(req) as resp:
        print(f"Batch {i//BATCH + 1}: inserted {len(batch)} contacts (HTTP {resp.status})")

print("Migration complete!")
