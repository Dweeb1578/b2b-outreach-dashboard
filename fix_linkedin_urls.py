"""Rebuild all search URLs using first name only (drop hashed last name)"""
import os
import json
from urllib.parse import quote_plus
from urllib.request import Request, urlopen

SUPABASE_URL = os.environ["SUPABASE_URL"]
SUPABASE_KEY = os.environ["SUPABASE_KEY"]

HEADERS = {
    "apikey": SUPABASE_KEY,
    "Authorization": f"Bearer {SUPABASE_KEY}",
    "Content-Type": "application/json",
}

def get(path):
    req = Request(f"{SUPABASE_URL}/rest/v1/{path}", headers=HEADERS)
    with urlopen(req) as r:
        return json.loads(r.read())

def patch(contact_id, data):
    req = Request(
        f"{SUPABASE_URL}/rest/v1/contacts?id=eq.{contact_id}",
        data=json.dumps(data).encode(),
        headers={**HEADERS, "Prefer": "return=minimal"},
        method="PATCH",
    )
    with urlopen(req) as r:
        return r.status

contacts = get("contacts?select=id,name,company,linkedin")
updated = 0
for c in contacts:
    li = c.get("linkedin", "") or ""
    # Skip real LinkedIn profile URLs
    if li.startswith("https://www.linkedin.com/in/") or li.startswith("https://linkedin.com/in/"):
        continue
    first_name = c["name"].split()[0]
    query = f'site:linkedin.com/in "{first_name}" "{c["company"]}"'
    new_url = f"https://www.google.com/search?q={quote_plus(query)}"
    patch(c["id"], {"linkedin": new_url})
    updated += 1

print(f"Rebuilt {updated} search URLs using first name only.")
