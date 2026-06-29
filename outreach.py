#!/usr/bin/env python3
"""
LinkedIn Outreach Tracker & Message Generator
Helps manage your LinkedIn networking pipeline with personalized messaging.
"""

import argparse
import csv
import io
import json
import os
import random
import sqlite3
import sys
import webbrowser
from datetime import datetime, timedelta
from pathlib import Path
from textwrap import dedent
from urllib.parse import quote_plus, urlencode

try:
    from urllib.request import Request, urlopen
    from urllib.error import HTTPError, URLError
except ImportError:
    pass  # handled at call site

# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------

DB_PATH = Path(__file__).parent / "outreach.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS contacts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    role        TEXT NOT NULL,
    company     TEXT NOT NULL,
    stage       TEXT DEFAULT '',
    linkedin    TEXT DEFAULT '',
    status      TEXT DEFAULT 'prospect',
    notes       TEXT DEFAULT '',
    created_at  TEXT DEFAULT (datetime('now')),
    updated_at  TEXT DEFAULT (datetime('now'))
);
"""

STATUSES = ["prospect", "requested", "connected", "messaged", "replied", "meeting", "skip"]


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute(SCHEMA)
    conn.commit()
    return conn


# ---------------------------------------------------------------------------
# Contact CRUD
# ---------------------------------------------------------------------------

def add_contact(name: str, role: str, company: str, stage: str = "",
                linkedin: str = "", notes: str = "") -> int:
    db = get_db()
    cur = db.execute(
        "INSERT INTO contacts (name, role, company, stage, linkedin, notes) VALUES (?,?,?,?,?,?)",
        (name, role, company, stage, linkedin, notes),
    )
    db.commit()
    return cur.lastrowid


def update_status(contact_id: int, status: str):
    if status not in STATUSES:
        raise ValueError(f"Invalid status '{status}'. Choose from: {', '.join(STATUSES)}")
    db = get_db()
    db.execute(
        "UPDATE contacts SET status=?, updated_at=datetime('now') WHERE id=?",
        (status, contact_id),
    )
    db.commit()


def update_notes(contact_id: int, notes: str):
    db = get_db()
    db.execute(
        "UPDATE contacts SET notes=?, updated_at=datetime('now') WHERE id=?",
        (notes, contact_id),
    )
    db.commit()


def delete_contact(contact_id: int):
    db = get_db()
    db.execute("DELETE FROM contacts WHERE id=?", (contact_id,))
    db.commit()


def get_contacts(status: str | None = None, role: str | None = None,
                 stage: str | None = None) -> list[sqlite3.Row]:
    db = get_db()
    clauses, params = [], []
    if status:
        clauses.append("status = ?")
        params.append(status)
    if role:
        clauses.append("LOWER(role) LIKE ?")
        params.append(f"%{role.lower()}%")
    if stage:
        clauses.append("LOWER(stage) LIKE ?")
        params.append(f"%{stage.lower()}%")
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    return db.execute(f"SELECT * FROM contacts{where} ORDER BY updated_at DESC", params).fetchall()


def get_contact(contact_id: int) -> sqlite3.Row | None:
    db = get_db()
    return db.execute("SELECT * FROM contacts WHERE id=?", (contact_id,)).fetchone()


# ---------------------------------------------------------------------------
# Message Generator
# ---------------------------------------------------------------------------

# Connection request notes (max 200 chars on LinkedIn)
CONNECTION_TEMPLATES = {
    "cmo": [
        "Hi {first_name}, I'm studying how SaaS marketing orgs are structured at the {stage} stage. As {role} at {company}, your perspective would be incredibly valuable. Would love to connect and learn.",
        "Hi {first_name}, I've been researching how {stage}-stage companies build their marketing engines. Would love to hear how you're thinking about it at {company}. Happy to share notes too.",
        "Hi {first_name}, I'm exploring how marketing leaders at {stage} SaaS companies prioritize channels and team structure. Your work at {company} caught my eye — would love to exchange ideas.",
    ],
    "marketing_manager": [
        "Hi {first_name}, I'm learning how marketing teams operate at {stage}-stage SaaS companies — the campaigns, tooling, and metrics that matter. Would love to hear about your experience at {company}.",
        "Hi {first_name}, researching how {stage} SaaS marketing teams prioritize between content, paid, and community. Your work at {company} looks interesting — would love to connect.",
        "Hi {first_name}, I'm building out a marketing function and learning from practitioners at companies like {company}. Would love to exchange notes on what's working at the {stage} stage.",
    ],
    "product_marketing": [
        "Hi {first_name}, I'm diving into how {stage}-stage SaaS companies approach positioning, messaging, and launches. Would love to learn from your PMM experience at {company}.",
        "Hi {first_name}, researching how product marketing teams at {stage} companies work cross-functionally with product and sales. Your work at {company} caught my attention — happy to share notes.",
        "Hi {first_name}, I'm studying how PMMs at {stage}-stage companies think about competitive positioning and sales enablement. Would love to hear how you approach it at {company}.",
    ],
    "growth": [
        "Hi {first_name}, I'm learning how {stage}-stage SaaS companies build growth loops — activation, retention, expansion. Would love to hear about your approach at {company}.",
        "Hi {first_name}, researching how growth teams at {stage} companies decide what to experiment on. Your work at {company} looks fascinating — happy to exchange ideas.",
        "Hi {first_name}, I'm studying how {stage} SaaS companies think about growth beyond just acquisition — the full funnel. Would love to connect and learn from your experience at {company}.",
    ],
    "default": [
        "Hi {first_name}, I'm researching how {stage}-stage SaaS companies build their marketing and growth functions. Your work at {company} caught my eye — would love to connect and exchange notes.",
        "Hi {first_name}, I've been learning from marketing and growth leaders at {stage} companies. Would love to hear your perspective from {company} — happy to share what I'm learning too.",
    ],
}

# Follow-up messages (after connection accepted)
FOLLOWUP_TEMPLATES = {
    "cmo": [
        dedent("""\
        Hey {first_name}, thanks for connecting!

        I've been studying how marketing orgs at {stage}-stage SaaS companies are structured — team composition, channel mix, how you measure what's working.

        As someone leading marketing at {company}, I'd love to hear what's top of mind for you right now. Even a 15-min chat would be super valuable.

        Happy to share what I've learned from other conversations too. Let me know if you're open to it!"""),
    ],
    "default": [
        dedent("""\
        Hey {first_name}, thanks for connecting!

        I've been learning from folks at {stage}-stage SaaS companies about how the marketing and growth function works in practice — what's prioritized, how teams are structured, and what metrics matter most.

        Given your role at {company}, I'd love to hear your take. Even a short 15-min chat would be incredibly helpful. Happy to share what I'm learning from these conversations too.

        Let me know if you're open to it!"""),
    ],
}


def _classify_role(role: str) -> str:
    role_lower = role.lower()
    if "cmo" in role_lower or "chief marketing" in role_lower:
        return "cmo"
    if "product marketing" in role_lower or "pmm" in role_lower:
        return "product_marketing"
    if "growth" in role_lower:
        return "growth"
    if "marketing" in role_lower:
        return "marketing_manager"
    return "default"


def generate_connection_note(contact: sqlite3.Row) -> str:
    role_key = _classify_role(contact["role"])
    templates = CONNECTION_TEMPLATES.get(role_key, CONNECTION_TEMPLATES["default"])
    template = random.choice(templates)
    first_name = contact["name"].split()[0]
    stage = contact["stage"] or "early"
    return template.format(
        first_name=first_name,
        role=contact["role"],
        company=contact["company"],
        stage=stage,
    )


def generate_followup(contact: sqlite3.Row) -> str:
    role_key = _classify_role(contact["role"])
    templates = FOLLOWUP_TEMPLATES.get(role_key, FOLLOWUP_TEMPLATES["default"])
    template = random.choice(templates)
    first_name = contact["name"].split()[0]
    stage = contact["stage"] or "early"
    return template.format(
        first_name=first_name,
        role=contact["role"],
        company=contact["company"],
        stage=stage,
    )


# ---------------------------------------------------------------------------
# CSV Import / Export
# ---------------------------------------------------------------------------

CSV_FIELDS = ["name", "role", "company", "stage", "linkedin", "notes"]
EXPORT_FIELDS = ["id", "name", "role", "company", "stage", "linkedin", "status", "notes", "created_at", "updated_at"]


def import_csv(filepath: str) -> int:
    count = 0
    with open(filepath, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            add_contact(
                name=row.get("name", "").strip(),
                role=row.get("role", "").strip(),
                company=row.get("company", "").strip(),
                stage=row.get("stage", "").strip(),
                linkedin=row.get("linkedin", "").strip(),
                notes=row.get("notes", "").strip(),
            )
            count += 1
    return count


def export_csv(filepath: str, status: str | None = None):
    contacts = get_contacts(status=status)
    with open(filepath, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=EXPORT_FIELDS)
        writer.writeheader()
        for c in contacts:
            writer.writerow({k: c[k] for k in EXPORT_FIELDS})


# ---------------------------------------------------------------------------
# Apollo.io Integration
# ---------------------------------------------------------------------------

CONFIG_PATH = Path(__file__).parent / ".env"

DEFAULT_TITLES = [
    "CMO", "Chief Marketing Officer",
    "VP Marketing", "VP of Marketing", "Vice President Marketing",
    "Head of Marketing", "Director of Marketing", "Marketing Director",
    "Marketing Manager", "Senior Marketing Manager",
    "Product Marketing Manager", "Head of Product Marketing", "PMM",
    "Growth Lead", "Head of Growth", "Growth Manager", "VP Growth",
    "Director of Growth",
]

APOLLO_STAGE_MAP = {
    "seed": "seed",
    "series a": "series_a",
    "series b": "series_b",
    "series_a": "series_a",
    "series_b": "series_b",
}


def _load_apollo_key() -> str | None:
    """Load Apollo API key from .env file or environment."""
    key = os.environ.get("APOLLO_API_KEY")
    if key:
        return key
    if CONFIG_PATH.exists():
        for line in CONFIG_PATH.read_text().splitlines():
            line = line.strip()
            if line.startswith("APOLLO_API_KEY="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return None


def _apollo_request(endpoint: str, body: dict) -> dict:
    """Make an authenticated request to Apollo.io API."""
    api_key = _load_apollo_key()
    if not api_key:
        raise RuntimeError(
            "Apollo API key not found. Set it up:\n"
            "  1. Get a free key at https://app.apollo.io/#/settings/integrations/api_keys\n"
            "  2. Save it:  python outreach.py config --apollo-key YOUR_KEY\n"
        )

    req = Request(
        f"https://api.apollo.io/api/v1/{endpoint}",
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Cache-Control": "no-cache",
            "User-Agent": "Mozilla/5.0",
            "Accept": "application/json",
            "X-Api-Key": api_key,
        },
        method="POST",
    )

    try:
        with urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except HTTPError as e:
        error_body = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Apollo API error ({e.code}): {error_body}")
    except URLError as e:
        raise RuntimeError(f"Network error: {e.reason}")


def apollo_search(titles: list[str] | None = None,
                  stages: list[str] | None = None,
                  keywords: list[str] | None = None,
                  locations: list[str] | None = None,
                  company_name: str | None = None,
                  company_domains: list[str] | None = None,
                  per_page: int = 25,
                  page: int = 1) -> dict:
    """Search Apollo.io for people matching filters. Returns raw API response."""
    body: dict = {
        "page": page,
        "per_page": per_page,
    }

    if titles:
        body["person_titles"] = titles
    if stages:
        mapped = [APOLLO_STAGE_MAP.get(s.lower(), s.lower()) for s in stages]
        body["organization_latest_funding_stage"] = mapped
    if keywords:
        body["q_organization_keyword_tags"] = keywords
    if locations:
        body["person_locations"] = locations
    if company_name:
        body["q_organization_name"] = company_name
    if company_domains:
        body["q_organization_domains"] = "\n".join(company_domains)

    return _apollo_request("mixed_people/api_search", body)


def apollo_org_search(stages: list[str] | None = None,
                      keywords: list[str] | None = None,
                      locations: list[str] | None = None,
                      per_page: int = 25,
                      page: int = 1) -> dict:
    """Search Apollo.io for organizations. Returns raw API response."""
    body: dict = {
        "page": page,
        "per_page": per_page,
    }

    if stages:
        mapped = [APOLLO_STAGE_MAP.get(s.lower(), s.lower()) for s in stages]
        body["organization_latest_funding_stage"] = mapped
    if keywords:
        body["q_organization_keyword_tags"] = keywords
    if locations:
        body["organization_locations"] = locations

    return _apollo_request("organizations/search", body)


def _linkedin_search_url(name: str, company: str) -> str:
    """Generate a Google search URL to find someone's LinkedIn profile."""
    first_name = name.split()[0]  # last name is obfuscated by Apollo, use first name only
    query = f'site:linkedin.com/in "{first_name}" "{company}"'
    return f"https://www.google.com/search?q={quote_plus(query)}"


def apollo_import_results(results: dict, search_stages: list[str] | None = None,
                          auto_add: bool = True) -> list[dict]:
    """Parse Apollo search results and optionally add to database.
    search_stages: the stages used in the search filter (used as fallback since
    the free tier doesn't return funding stage in the response)."""
    people = results.get("people") or []
    imported = []

    # Build a display-friendly stage from the search filters
    fallback_stage = ""
    if search_stages:
        normalized = [s.replace("_", " ").title() for s in search_stages]
        fallback_stage = "/".join(normalized) if len(normalized) <= 2 else normalized[0]

    for person in people:
        first = person.get("first_name", "")
        last = person.get("last_name") or person.get("last_name_obfuscated", "")
        name = person.get("name") or f"{first} {last}".strip()
        if not name or name == last:  # skip if only obfuscated last name
            continue

        role = person.get("title", "")
        org = person.get("organization") or {}
        company = org.get("name") or person.get("organization_name", "")

        # Use API-provided LinkedIn URL if available, else generate a search link
        linkedin = person.get("linkedin_url", "")
        if not linkedin and name and company:
            linkedin = _linkedin_search_url(name, company)

        # Use API-provided stage if available, else use the search filter stage
        stage_raw = org.get("latest_funding_stage") or ""
        stage = stage_raw.replace("_", " ").title() if stage_raw else fallback_stage

        record = {
            "name": name,
            "role": role,
            "company": company,
            "stage": stage,
            "linkedin": linkedin,
        }

        if auto_add and name and company:
            add_contact(name=name, role=role, company=company,
                        stage=stage, linkedin=linkedin)
        imported.append(record)

    return imported


# ---------------------------------------------------------------------------
# Crunchbase Browse Helper (no API key needed)
# ---------------------------------------------------------------------------

CRUNCHBASE_BASE = "https://www.crunchbase.com/discover/organization.companies"

def crunchbase_url(stages: list[str] | None = None,
                   categories: list[str] | None = None) -> str:
    """Build a Crunchbase Discover URL with pre-applied filters.
    Opens in browser for manual browsing — no API key required."""
    # Crunchbase uses hash-based filter params in their Discover page
    # This generates a useful starting URL
    params = []
    if stages:
        stage_str = ",".join(stages)
        params.append(f"last_funding_type={quote_plus(stage_str)}")
    if categories:
        cat_str = ",".join(categories)
        params.append(f"categories={quote_plus(cat_str)}")
    url = CRUNCHBASE_BASE
    if params:
        url += "?" + "&".join(params)
    return url


# ---------------------------------------------------------------------------
# Display (Rich)
# ---------------------------------------------------------------------------

_console = None

def _get_console():
    global _console
    if _console is None:
        from rich.console import Console
        # Force UTF-8 output on Windows to avoid cp1252 encoding errors with unicode
        out = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace", line_buffering=True)
        _console = Console(file=out, force_terminal=True)
    return _console


def _status_color(status: str) -> str:
    return {
        "prospect": "dim",
        "requested": "yellow",
        "connected": "cyan",
        "messaged": "blue",
        "replied": "green",
        "meeting": "bold green",
        "skip": "red",
    }.get(status, "white")


def display_contacts(contacts: list[sqlite3.Row]):
    from rich.table import Table
    console = _get_console()

    if not contacts:
        console.print("[dim]No contacts found.[/dim]")
        return

    table = Table(title="Outreach Pipeline", show_lines=False)
    table.add_column("ID", style="dim", width=4)
    table.add_column("Name", style="bold")
    table.add_column("Role")
    table.add_column("Company")
    table.add_column("Stage", width=10)
    table.add_column("Status")
    table.add_column("Updated", width=12)
    table.add_column("Notes", max_width=30)

    for c in contacts:
        color = _status_color(c["status"])
        updated = c["updated_at"][:10] if c["updated_at"] else ""
        table.add_row(
            str(c["id"]), c["name"], c["role"], c["company"],
            c["stage"], f"[{color}]{c['status']}[/{color}]",
            updated, (c["notes"] or "")[:30],
        )

    console.print(table)


def display_dashboard():
    from rich.panel import Panel
    from rich.table import Table
    from rich.columns import Columns
    console = _get_console()

    db = get_db()

    # Status breakdown
    rows = db.execute(
        "SELECT status, COUNT(*) as cnt FROM contacts GROUP BY status ORDER BY cnt DESC"
    ).fetchall()
    total = sum(r["cnt"] for r in rows)

    status_table = Table(title="Pipeline Status", show_edge=False)
    status_table.add_column("Status")
    status_table.add_column("Count", justify="right")
    status_table.add_column("Bar", min_width=20)
    for r in rows:
        color = _status_color(r["status"])
        bar_len = int((r["cnt"] / max(total, 1)) * 20)
        bar = "█" * bar_len + "░" * (20 - bar_len)
        status_table.add_row(
            f"[{color}]{r['status']}[/{color}]",
            str(r["cnt"]),
            f"[{color}]{bar}[/{color}]",
        )
    status_table.add_row("[bold]Total[/bold]", f"[bold]{total}[/bold]", "")

    # Role breakdown
    role_rows = db.execute(
        "SELECT role, COUNT(*) as cnt FROM contacts GROUP BY role ORDER BY cnt DESC LIMIT 8"
    ).fetchall()
    role_table = Table(title="Top Roles", show_edge=False)
    role_table.add_column("Role")
    role_table.add_column("Count", justify="right")
    for r in role_rows:
        role_table.add_row(r["role"], str(r["cnt"]))

    # Stage breakdown
    stage_rows = db.execute(
        "SELECT stage, COUNT(*) as cnt FROM contacts WHERE stage != '' GROUP BY stage ORDER BY cnt DESC"
    ).fetchall()
    stage_table = Table(title="By Stage", show_edge=False)
    stage_table.add_column("Stage")
    stage_table.add_column("Count", justify="right")
    for r in stage_rows:
        stage_table.add_row(r["stage"], str(r["cnt"]))

    # Contacts needing action
    followups = db.execute(
        "SELECT * FROM contacts WHERE status = 'connected' ORDER BY updated_at ASC LIMIT 5"
    ).fetchall()

    console.print()
    console.print(Panel("[bold]📊 Outreach Dashboard[/bold]", expand=False))
    console.print(Columns([status_table, role_table, stage_table], padding=(0, 4)))

    if followups:
        console.print()
        console.print("[bold yellow]⚡ Action needed — connected but not yet messaged:[/bold yellow]")
        for c in followups:
            console.print(f"  [cyan]#{c['id']}[/cyan] {c['name']} ({c['role']} @ {c['company']})")
    console.print()


def display_message(label: str, message: str):
    from rich.panel import Panel
    console = _get_console()
    char_count = len(message)
    footer = f"[dim]{char_count} chars"
    if char_count > 200:
        footer += " ⚠️  over 200-char LinkedIn connection note limit"
    footer += "[/dim]"
    console.print(Panel(message, title=f"[bold]{label}[/bold]", subtitle=footer, expand=False))


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="outreach",
        description="LinkedIn Outreach Tracker & Message Generator",
    )
    sub = parser.add_subparsers(dest="command")

    # add
    p_add = sub.add_parser("add", help="Add a new contact")
    p_add.add_argument("name", help="Full name")
    p_add.add_argument("role", help="Job title (e.g. 'CMO', 'Growth Lead')")
    p_add.add_argument("company", help="Company name")
    p_add.add_argument("--stage", default="", help="Funding stage (Seed, Series A, Series B)")
    p_add.add_argument("--linkedin", default="", help="LinkedIn profile URL")
    p_add.add_argument("--notes", default="", help="Additional notes")

    # list
    p_list = sub.add_parser("list", help="List contacts")
    p_list.add_argument("--status", choices=STATUSES, help="Filter by status")
    p_list.add_argument("--role", help="Filter by role (partial match)")
    p_list.add_argument("--stage", help="Filter by stage (partial match)")

    # status
    p_status = sub.add_parser("status", help="Update contact status")
    p_status.add_argument("id", type=int, help="Contact ID")
    p_status.add_argument("new_status", choices=STATUSES, help="New status")

    # note
    p_note = sub.add_parser("note", help="Update contact notes")
    p_note.add_argument("id", type=int, help="Contact ID")
    p_note.add_argument("text", help="Note text")

    # delete
    p_del = sub.add_parser("delete", help="Delete a contact")
    p_del.add_argument("id", type=int, help="Contact ID")

    # message
    p_msg = sub.add_parser("message", help="Generate a personalized message")
    p_msg.add_argument("id", type=int, help="Contact ID")
    p_msg.add_argument("--type", choices=["connect", "followup"], default="connect",
                       help="Message type: 'connect' (connection note) or 'followup' (after accepted)")

    # import
    p_imp = sub.add_parser("import", help="Import contacts from CSV")
    p_imp.add_argument("file", help="Path to CSV file")

    # export
    p_exp = sub.add_parser("export", help="Export contacts to CSV")
    p_exp.add_argument("file", help="Output CSV file path")
    p_exp.add_argument("--status", choices=STATUSES, help="Filter by status")

    # dashboard
    sub.add_parser("dashboard", help="Show outreach dashboard")

    # batch-message
    p_batch = sub.add_parser("batch", help="Generate messages for all contacts with a given status")
    p_batch.add_argument("--status", default="prospect", choices=STATUSES,
                         help="Generate connection notes for contacts with this status")
    p_batch.add_argument("--type", choices=["connect", "followup"], default="connect")

    # config
    p_cfg = sub.add_parser("config", help="Configure API keys")
    p_cfg.add_argument("--apollo-key", help="Set Apollo.io API key")

    # search (Apollo)
    p_search = sub.add_parser("search", help="Search Apollo.io for marketing/growth contacts")
    p_search.add_argument("--titles", nargs="+",
                          help="Job titles to search (default: marketing & growth roles)")
    p_search.add_argument("--stages", nargs="+", default=["seed", "series a", "series b"],
                          help="Funding stages (default: seed, series a, series b)")
    p_search.add_argument("--keywords", nargs="+", default=["SaaS"],
                          help="Company keywords (default: SaaS)")
    p_search.add_argument("--locations", nargs="+",
                          help="Person locations (e.g. 'United States' 'United Kingdom')")
    p_search.add_argument("--limit", type=int, default=25,
                          help="Results per page (default: 25, max: 100)")
    p_search.add_argument("--page", type=int, default=1, help="Page number")
    p_search.add_argument("--no-import", action="store_true",
                          help="Preview results without importing into pipeline")

    # crunchbase
    p_cb = sub.add_parser("crunchbase", help="Open Crunchbase Discover with pre-filtered search")
    p_cb.add_argument("--stages", nargs="+", default=["seed", "series_a", "series_b"],
                      help="Funding stages")
    p_cb.add_argument("--categories", nargs="+", default=["SaaS", "Software"],
                      help="Industry categories")

    # companies (Apollo org search)
    p_orgs = sub.add_parser("companies", help="Find SaaS companies by funding stage via Apollo")
    p_orgs.add_argument("--stages", nargs="+", default=["seed", "series a", "series b"],
                        help="Funding stages (default: seed, series a, series b)")
    p_orgs.add_argument("--keywords", nargs="+", default=["SaaS"],
                        help="Company keywords (default: SaaS)")
    p_orgs.add_argument("--locations", nargs="+",
                        help="Company HQ locations (e.g. 'United States')")
    p_orgs.add_argument("--limit", type=int, default=25, help="Results per page")
    p_orgs.add_argument("--page", type=int, default=1, help="Page number")
    p_orgs.add_argument("--save", help="Save company list to a file (one per line)")

    # discover (Crunchbase companies CSV/list → Apollo people search)
    p_disc = sub.add_parser("discover",
        help="Find marketing/growth people at specific companies (from CSV, company list, or Apollo org search)")
    p_disc_source = p_disc.add_mutually_exclusive_group()
    p_disc_source.add_argument("--csv", help="CSV file with company names (column: 'company' or 'name' or 'Organization Name')")
    p_disc_source.add_argument("--companies", nargs="+", help="Company names to search")
    p_disc_source.add_argument("--file", help="Text file with one company name per line")
    p_disc.add_argument("--titles", nargs="+",
                        help="Job titles to search (default: marketing & growth roles)")
    p_disc.add_argument("--stage", default="",
                        help="Tag imported contacts with this funding stage")
    p_disc.add_argument("--limit", type=int, default=5,
                        help="Max people to find per company (default: 5)")
    p_disc.add_argument("--no-import", action="store_true",
                        help="Preview without importing")

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()
    console = _get_console()

    if not args.command:
        parser.print_help()
        return

    if args.command == "add":
        cid = add_contact(args.name, args.role, args.company, args.stage, args.linkedin, args.notes)
        console.print(f"[green]✓[/green] Added [bold]{args.name}[/bold] (#{cid})")
        msg = generate_connection_note(get_contact(cid))
        display_message("Suggested connection note", msg)

    elif args.command == "list":
        contacts = get_contacts(status=args.status, role=args.role, stage=args.stage)
        display_contacts(contacts)

    elif args.command == "status":
        update_status(args.id, args.new_status)
        c = get_contact(args.id)
        console.print(f"[green]✓[/green] Updated [bold]{c['name']}[/bold] → [cyan]{args.new_status}[/cyan]")
        if args.new_status == "connected":
            console.print("[yellow]Tip:[/yellow] Run [bold]outreach message {0} --type followup[/bold] to get a follow-up message.".format(args.id))

    elif args.command == "note":
        update_notes(args.id, args.text)
        console.print(f"[green]✓[/green] Note updated for contact #{args.id}")

    elif args.command == "delete":
        c = get_contact(args.id)
        if c:
            delete_contact(args.id)
            console.print(f"[red]✗[/red] Deleted [bold]{c['name']}[/bold]")
        else:
            console.print(f"[red]Contact #{args.id} not found[/red]")

    elif args.command == "message":
        c = get_contact(args.id)
        if not c:
            console.print(f"[red]Contact #{args.id} not found[/red]")
            return
        if args.type == "connect":
            msg = generate_connection_note(c)
            display_message(f"Connection note for {c['name']}", msg)
        else:
            msg = generate_followup(c)
            display_message(f"Follow-up message for {c['name']}", msg)

    elif args.command == "import":
        count = import_csv(args.file)
        console.print(f"[green]✓[/green] Imported [bold]{count}[/bold] contacts from {args.file}")

    elif args.command == "export":
        export_csv(args.file, status=args.status)
        console.print(f"[green]✓[/green] Exported to {args.file}")

    elif args.command == "dashboard":
        display_dashboard()

    elif args.command == "batch":
        contacts = get_contacts(status=args.status)
        if not contacts:
            console.print(f"[dim]No contacts with status '{args.status}'[/dim]")
            return
        for c in contacts:
            if args.type == "connect":
                msg = generate_connection_note(c)
                label = f"#{c['id']} {c['name']} — Connection note"
            else:
                msg = generate_followup(c)
                label = f"#{c['id']} {c['name']} — Follow-up"
            display_message(label, msg)
            console.print()

    elif args.command == "config":
        if args.apollo_key:
            # Write/update .env file
            lines = []
            replaced = False
            if CONFIG_PATH.exists():
                for line in CONFIG_PATH.read_text().splitlines():
                    if line.startswith("APOLLO_API_KEY="):
                        lines.append(f"APOLLO_API_KEY={args.apollo_key}")
                        replaced = True
                    else:
                        lines.append(line)
            if not replaced:
                lines.append(f"APOLLO_API_KEY={args.apollo_key}")
            CONFIG_PATH.write_text("\n".join(lines) + "\n")
            console.print("[green]✓[/green] Apollo API key saved to .env")
        else:
            key = _load_apollo_key()
            if key:
                masked = key[:8] + "..." + key[-4:]
                console.print(f"Apollo API key: [cyan]{masked}[/cyan]")
            else:
                console.print("[dim]No Apollo API key configured.[/dim]")
                console.print("Set one with: [bold]python outreach.py config --apollo-key YOUR_KEY[/bold]")

    elif args.command == "search":
        from rich.table import Table

        titles = args.titles or DEFAULT_TITLES
        console.print(f"[bold]Searching Apollo.io...[/bold]")
        console.print(f"  Titles: {', '.join(titles[:5])}{'...' if len(titles) > 5 else ''}")
        console.print(f"  Stages: {', '.join(args.stages)}")
        console.print(f"  Keywords: {', '.join(args.keywords)}")
        if args.locations:
            console.print(f"  Locations: {', '.join(args.locations)}")
        console.print()

        try:
            results = apollo_search(
                titles=titles,
                stages=args.stages,
                keywords=args.keywords,
                locations=args.locations,
                per_page=min(args.limit, 100),
                page=args.page,
            )
        except RuntimeError as e:
            console.print(f"[red]{e}[/red]")
            return

        total = results.get("pagination", {}).get("total_entries", 0)
        people = results.get("people") or []

        if not people:
            console.print("[dim]No results found. Try broader filters.[/dim]")
            return

        console.print(f"[green]Found {total} total matches[/green] (showing {len(people)} on page {args.page})")
        console.print()

        table = Table(title="Apollo Search Results", show_lines=False)
        table.add_column("#", style="dim", width=3)
        table.add_column("Name", style="bold")
        table.add_column("Title")
        table.add_column("Company")
        table.add_column("Stage")
        table.add_column("LinkedIn")

        # Determine fallback stage label from search filters
        stage_label = ""
        if args.stages:
            normalized = [s.replace("_", " ").title() for s in args.stages]
            stage_label = "/".join(normalized) if len(normalized) <= 2 else normalized[0]

        for i, person in enumerate(people, 1):
            first = person.get("first_name", "")
            last = person.get("last_name") or person.get("last_name_obfuscated", "")
            name = person.get("name") or f"{first} {last}".strip()
            org = person.get("organization") or {}
            stage_raw = org.get("latest_funding_stage") or ""
            stage = stage_raw.replace("_", " ").title() if stage_raw else stage_label
            linkedin = person.get("linkedin_url", "")
            li_display = "✓ direct" if linkedin else "search"
            table.add_row(
                str(i), name,
                person.get("title", ""),
                org.get("name") or person.get("organization_name", ""),
                stage, li_display,
            )

        console.print(table)
        console.print()

        if args.no_import:
            console.print("[dim]Preview mode — contacts not imported. Remove --no-import to add them.[/dim]")
        else:
            imported = apollo_import_results(results, search_stages=args.stages, auto_add=True)
            console.print(f"[green]✓[/green] Imported [bold]{len(imported)}[/bold] contacts into pipeline as 'prospect'")
            console.print("[yellow]Tip:[/yellow] Run [bold]python outreach.py batch[/bold] to generate connection notes for all prospects")

        if total > args.page * args.limit:
            next_page = args.page + 1
            console.print(f"\n[dim]More results available. Run with --page {next_page} to see next page.[/dim]")

    elif args.command == "crunchbase":
        url = crunchbase_url(stages=args.stages, categories=args.categories)
        console.print("[bold]Opening Crunchbase Discover...[/bold]")
        console.print(f"[dim]{url}[/dim]")
        console.print()
        console.print("After browsing, feed companies into the pipeline:")
        console.print("  [bold]python outreach.py discover --companies CompanyA CompanyB[/bold]")
        console.print("  [bold]python outreach.py discover --csv crunchbase_export.csv[/bold]")
        webbrowser.open(url)

    elif args.command == "companies":
        from rich.table import Table

        console.print("[bold]Searching Apollo for companies...[/bold]")
        console.print(f"  Stages: {', '.join(args.stages)}")
        console.print(f"  Keywords: {', '.join(args.keywords)}")
        if args.locations:
            console.print(f"  Locations: {', '.join(args.locations)}")
        console.print()

        try:
            results = apollo_org_search(
                stages=args.stages,
                keywords=args.keywords,
                locations=args.locations,
                per_page=min(args.limit, 100),
                page=args.page,
            )
        except RuntimeError as e:
            console.print(f"[red]{e}[/red]")
            return

        orgs = results.get("organizations") or []
        if not orgs:
            console.print("[dim]No companies found. Try broader filters.[/dim]")
            return

        table = Table(title="Companies Found", show_lines=False)
        table.add_column("#", style="dim", width=3)
        table.add_column("Company", style="bold")
        table.add_column("Industry")
        table.add_column("Employees", justify="right")
        table.add_column("Location")
        table.add_column("Website")

        company_names = []
        for i, org in enumerate(orgs, 1):
            name = org.get("name", "")
            company_names.append(name)
            industry = org.get("industry", "") or ""
            employees = str(org.get("estimated_num_employees", "")) or ""
            city = org.get("city", "") or ""
            state = org.get("state", "") or ""
            loc = f"{city}, {state}" if city and state else city or state
            website = org.get("primary_domain", "") or ""
            table.add_row(str(i), name, industry[:30], employees, loc[:25], website)

        console.print(table)
        console.print()
        console.print(f"[green]Found {len(orgs)} companies.[/green]")

        if args.save:
            Path(args.save).write_text("\n".join(company_names) + "\n", encoding="utf-8")
            console.print(f"[green]✓[/green] Saved to {args.save}")

        console.print()
        console.print("[yellow]Next step:[/yellow] Find marketing/growth people at these companies:")
        if args.save:
            console.print(f"  [bold]python outreach.py discover --file {args.save}[/bold]")
        else:
            preview = " ".join(f'"{n}"' for n in company_names[:3])
            console.print(f"  [bold]python outreach.py discover --companies {preview}[/bold]")

    elif args.command == "discover":
        from rich.table import Table
        import time

        # Resolve company list from source
        company_names = []

        if args.companies:
            company_names = args.companies
        elif args.csv:
            with open(args.csv, newline="", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    # Support Crunchbase export ("Organization Name") and generic ("company"/"name")
                    name = (row.get("Organization Name") or row.get("company")
                            or row.get("Company") or row.get("name") or row.get("Name") or "").strip()
                    if name:
                        company_names.append(name)
        elif args.file:
            company_names = [
                line.strip() for line in Path(args.file).read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]

        if not company_names:
            console.print("[red]No companies provided.[/red] Use --companies, --csv, or --file.")
            console.print()
            console.print("Example workflows:")
            console.print("  [bold]python outreach.py discover --companies Notion Figma Linear[/bold]")
            console.print("  [bold]python outreach.py crunchbase[/bold]  (browse → export CSV)")
            console.print("  [bold]python outreach.py discover --csv crunchbase_export.csv[/bold]")
            console.print("  [bold]python outreach.py companies --save companies.txt[/bold]")
            console.print("  [bold]python outreach.py discover --file companies.txt[/bold]")
            return

        titles = args.titles or DEFAULT_TITLES
        total_imported = 0
        stage_tag = args.stage

        console.print(f"[bold]Discovering marketing/growth contacts at {len(company_names)} companies...[/bold]")
        console.print(f"  Roles: {', '.join(titles[:5])}{'...' if len(titles) > 5 else ''}")
        if stage_tag:
            console.print(f"  Stage tag: {stage_tag}")
        console.print()

        for idx, company in enumerate(company_names, 1):
            console.print(f"[cyan][{idx}/{len(company_names)}][/cyan] Searching [bold]{company}[/bold]...")

            try:
                results = apollo_search(
                    titles=titles,
                    company_name=company,
                    per_page=min(args.limit, 25),
                )
            except RuntimeError as e:
                console.print(f"  [red]Error: {e}[/red]")
                continue

            people = results.get("people") or []
            if not people:
                console.print(f"  [dim]No marketing/growth contacts found[/dim]")
                continue

            # Filter: only keep people whose org name closely matches our query
            company_lower = company.lower().strip()
            matched = 0
            for person in people:
                first = person.get("first_name", "")
                last = person.get("last_name") or person.get("last_name_obfuscated", "")
                name = person.get("name") or f"{first} {last}".strip()
                org = person.get("organization") or {}
                role = person.get("title", "")
                org_name = org.get("name") or person.get("organization_name", "")

                # Strict match: org name must be the company query (possibly with
                # a suffix like Inc, Labs, AI, .io, etc.) — reject fuzzy matches
                org_lower = org_name.lower().strip()
                # Strip common suffixes for comparison
                def _normalize(s):
                    import re
                    s = re.sub(r'\s*[\(\[].*?[\)\]]', '', s)  # remove parentheticals
                    s = re.sub(r'\b(inc|llc|ltd|corp|co|gmbh|limited|pvt|pte|labs?|\.io|\.ai|\.com|\.co)\b', '', s, flags=re.IGNORECASE)
                    s = re.sub(r'[^a-z0-9]', '', s.lower())
                    return s
                norm_org = _normalize(org_name)
                norm_query = _normalize(company)
                # Allow exact match or plural only (e.g. "codex" matches "codex labs" after normalization)
                if norm_org != norm_query:
                    continue

                linkedin = person.get("linkedin_url", "")
                if not linkedin and name and org_name:
                    linkedin = _linkedin_search_url(name, org_name)

                stage = stage_tag
                if not stage:
                    stage_raw = org.get("latest_funding_stage") or ""
                    stage = stage_raw.replace("_", " ").title() if stage_raw else ""

                if not args.no_import and name and org_name:
                    add_contact(name=name, role=role, company=org_name,
                                stage=stage, linkedin=linkedin)
                    total_imported += 1

                status_icon = "[green]✓[/green]" if not args.no_import else " "
                console.print(f"  {status_icon} {name} — {role} @ {org_name}")
                matched += 1

            if matched == 0 and people:
                console.print(f"  [dim]No exact company match (Apollo returned fuzzy results)[/dim]")

            # Brief pause between companies to avoid rate limits
            if idx < len(company_names):
                time.sleep(0.5)

        console.print()
        if args.no_import:
            console.print(f"[dim]Preview mode — {total_imported} contacts shown. Remove --no-import to add them.[/dim]")
        else:
            console.print(f"[green]✓ Imported {total_imported} contacts[/green] into pipeline as 'prospect'")
            console.print("[yellow]Next:[/yellow] [bold]python outreach.py batch[/bold] to generate connection notes")


if __name__ == "__main__":
    main()
