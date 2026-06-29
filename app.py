import streamlit as st
from supabase import create_client, Client
from groq import Groq
from datetime import datetime
from itertools import groupby
from urllib.parse import urlencode
from urllib.request import urlopen, Request
from urllib.error import HTTPError
import json
import re

# ---------------------------------------------------------------------------
# Page config
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="Outreach Pipeline",
    page_icon="🤝",
    layout="wide",
)

# ---------------------------------------------------------------------------
# Custom CSS — dark mode, clean layout
# ---------------------------------------------------------------------------

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

/* ── Global overrides ──────────────────────────────────────────────────── */
html, body, [data-testid="stAppViewContainer"], [data-testid="stApp"] {
    font-family: 'Inter', sans-serif;
}

/* Hide the default Streamlit header bar for a cleaner look */
header[data-testid="stHeader"] {
    background: rgba(15,15,23,0.8) !important;
    backdrop-filter: blur(12px);
}

/* Sidebar */
[data-testid="stSidebar"] {
    background: #12121e !important;
    border-right: 1px solid rgba(124,58,237,0.15);
}
[data-testid="stSidebar"] [data-testid="stMarkdown"] p {
    font-size: 0.88rem;
}

/* ── Stat cards ────────────────────────────────────────────────────────── */
.stat-card {
    background: linear-gradient(145deg, #1a1a2e, #16162a);
    border: 1px solid rgba(124,58,237,0.18);
    border-radius: 14px;
    padding: 20px 16px;
    text-align: center;
    transition: border-color 0.25s ease, transform 0.2s ease;
}
.stat-card:hover {
    border-color: rgba(124,58,237,0.45);
    transform: translateY(-2px);
}
.stat-card .value {
    font-size: 1.9rem;
    font-weight: 700;
    line-height: 1.1;
    letter-spacing: -0.02em;
}
.stat-card .label {
    font-size: 0.68rem;
    color: #777;
    margin-top: 6px;
    text-transform: uppercase;
    letter-spacing: 0.1em;
    font-weight: 500;
}

/* ── Badges ────────────────────────────────────────────────────────────── */
.badge {
    display: inline-block;
    padding: 3px 12px;
    border-radius: 20px;
    font-size: 0.7rem;
    font-weight: 600;
    letter-spacing: 0.05em;
    text-transform: uppercase;
}

/* ── Company / section headers ─────────────────────────────────────────── */
.section-header {
    background: linear-gradient(90deg, rgba(124,58,237,0.08), transparent);
    border-left: 3px solid #7c3aed;
    border-radius: 0 10px 10px 0;
    padding: 10px 16px;
    margin: 20px 0 8px 0;
    font-weight: 600;
    font-size: 0.95rem;
    color: #d0d0f0;
    display: flex;
    align-items: center;
    gap: 8px;
}
.section-header .meta {
    font-size: 0.72rem;
    color: #666;
    font-weight: 400;
    margin-left: auto;
}

/* ── Score pill ─────────────────────────────────────────────────────────── */
.score-pill {
    display: inline-flex;
    align-items: center;
    gap: 3px;
    padding: 2px 10px;
    border-radius: 20px;
    font-size: 0.72rem;
    font-weight: 700;
}

/* ── Funnel bar ────────────────────────────────────────────────────────── */
.funnel-bar {
    display: flex;
    gap: 3px;
    border-radius: 8px;
    overflow: hidden;
    height: 8px;
    background: #1a1a2e;
    margin-top: 8px;
}
.funnel-bar .seg {
    height: 100%;
    transition: width 0.4s ease;
    border-radius: 2px;
}

/* ── Funnel legend ─────────────────────────────────────────────────────── */
.funnel-legend {
    display: flex;
    gap: 16px;
    flex-wrap: wrap;
    margin-top: 8px;
}
.funnel-legend .item {
    display: flex;
    align-items: center;
    gap: 5px;
    font-size: 0.72rem;
    color: #888;
}
.funnel-legend .dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    display: inline-block;
}

/* ── Better expander styling ───────────────────────────────────────────── */
[data-testid="stExpander"] {
    background: #14142a !important;
    border: 1px solid rgba(124,58,237,0.12) !important;
    border-radius: 10px !important;
    margin-bottom: 6px !important;
}
[data-testid="stExpander"] summary {
    font-size: 0.88rem !important;
}

/* ── Tabs ──────────────────────────────────────────────────────────────── */
button[data-baseweb="tab"] {
    font-size: 0.85rem !important;
    font-weight: 500 !important;
    letter-spacing: 0.02em;
}

/* ── Buttons ───────────────────────────────────────────────────────────── */
.stButton > button {
    border-radius: 8px !important;
    font-size: 0.82rem !important;
    font-weight: 500 !important;
    transition: all 0.2s ease !important;
}
.stButton > button:hover {
    transform: translateY(-1px) !important;
}

/* ── Dividers ──────────────────────────────────────────────────────────── */
hr {
    border-color: rgba(124,58,237,0.1) !important;
}

/* ── Hide decoration / footer ──────────────────────────────────────────── */
footer { display: none; }
#MainMenu { display: none; }

/* ── Page title ────────────────────────────────────────────────────────── */
.page-title {
    font-size: 1.5rem;
    font-weight: 700;
    color: #e0e0f0;
    margin-bottom: 4px;
}
.page-title .accent { color: #7c3aed; }
.page-subtitle {
    font-size: 0.82rem;
    color: #666;
    margin-bottom: 20px;
}
</style>
""", unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# Clients
# ---------------------------------------------------------------------------

@st.cache_resource
def get_supabase() -> Client:
    return create_client(st.secrets["SUPABASE_URL"], st.secrets["SUPABASE_KEY"])

@st.cache_resource
def get_groq() -> Groq:
    return Groq(api_key=st.secrets["GROQ_API_KEY"])

supabase = get_supabase()

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

STATUSES = ["prospect", "requested", "connected", "messaged", "replied", "meeting", "skip"]

STATUS_COLOR = {
    "prospect":  ("#9ca3af", "#1f1f2e"),
    "requested": ("#f59e0b", "#2a1f00"),
    "connected": ("#06b6d4", "#00202a"),
    "messaged":  ("#7c3aed", "#1a0d42"),
    "replied":   ("#22c55e", "#082810"),
    "meeting":   ("#10b981", "#002a20"),
    "skip":      ("#ef4444", "#2a0a0d"),
}

STATUS_EMOJI = {
    "prospect": "👤", "requested": "📨", "connected": "🤝",
    "messaged": "💬", "replied": "↩️", "meeting": "📅", "skip": "⏭️",
}

FUNNEL_ORDER = ["prospect", "requested", "connected", "messaged", "replied", "meeting"]

# Alex's profile for relevance scoring
ALEX_PROFILE = """
Alex Rivera works at Acme (early-stage B2B SaaS, AI-native billing platform).
His background: content marketing, SEO strategy, product marketing, product-led growth (PLG),
building marketing systems from 0-1 at early-stage startups.
Certifications: Content Strategy, Product Marketing, PLG (Pendo), Content Marketing (HubSpot).
He wants to learn from marketing/growth practitioners at Seed–Series B SaaS companies.
"""

# ---------------------------------------------------------------------------
# DB helpers
# ---------------------------------------------------------------------------

def get_contacts(status=None, stage=None, search=None, sort_by_score=True):
    q = supabase.table("contacts").select("*")
    if status:
        q = q.eq("status", status)
    if stage:
        q = q.ilike("stage", f"%{stage}%")
    if search:
        q = q.or_(f"name.ilike.%{search}%,company.ilike.%{search}%,role.ilike.%{search}%")
    if sort_by_score:
        q = q.order("relevance_score", desc=True).order("company")
    else:
        q = q.order("company")
    return q.execute().data


def update_status(contact_id: int, new_status: str):
    supabase.table("contacts").update({
        "status": new_status,
        "updated_at": datetime.utcnow().isoformat(),
    }).eq("id", contact_id).execute()


def add_note(contact_id: int, note: str):
    supabase.table("contacts").update({
        "notes": note,
        "updated_at": datetime.utcnow().isoformat(),
    }).eq("id", contact_id).execute()


def save_linkedin(contact_id: int, url: str):
    supabase.table("contacts").update({
        "linkedin": url,
        "updated_at": datetime.utcnow().isoformat(),
    }).eq("id", contact_id).execute()


def delete_contact(contact_id: int):
    supabase.table("contacts").delete().eq("id", contact_id).execute()


# ---------------------------------------------------------------------------
# Groups
# ---------------------------------------------------------------------------

def get_groups():
    return supabase.table("groups").select("*").order("created_at", desc=True).execute().data

def create_group(name: str) -> int:
    res = supabase.table("groups").insert({"name": name}).execute()
    return res.data[0]["id"]

def delete_group(group_id: int):
    supabase.table("groups").delete().eq("id", group_id).execute()

def add_contacts_to_group(contact_ids: list[int], group_id: int):
    rows = [{"contact_id": cid, "group_id": group_id} for cid in contact_ids]
    supabase.table("contact_groups").upsert(rows).execute()

def get_group_contacts(group_id: int) -> list[dict]:
    res = supabase.table("contact_groups")\
        .select("contact_id, contacts(*)")\
        .eq("group_id", group_id)\
        .execute()
    return [row["contacts"] for row in res.data if row.get("contacts")]

def remove_from_group(contact_id: int, group_id: int):
    supabase.table("contact_groups").delete()\
        .eq("contact_id", contact_id).eq("group_id", group_id).execute()


# ---------------------------------------------------------------------------
# People Data Labs enrichment
# ---------------------------------------------------------------------------

def pdl_enrich_contact(first_name: str, company: str, pdl_key: str) -> str | None:
    """Call PDL person enrich API. Returns LinkedIn URL or None."""
    params = urlencode({
        "api_key": pdl_key,
        "first_name": first_name,
        "company": company,
        "min_likelihood": 2,
        "required": "linkedin_url",
    })
    try:
        req = Request(f"https://api.peopledatalabs.com/v5/person/enrich?{params}")
        with urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read())
            return data.get("data", {}).get("linkedin_url") or None
    except HTTPError as e:
        if e.code == 404:
            return None  # no match found
        raise
    except Exception:
        return None


def enrich_all_with_pdl(pdl_key: str) -> tuple[int, int]:
    """Enrich all contacts missing real LinkedIn URLs using PDL. Returns (found, total_checked)."""
    contacts = supabase.table("contacts").select("id,name,company,linkedin").execute().data
    found = 0
    checked = 0
    for c in contacts:
        li = c.get("linkedin", "") or ""
        if li.startswith("https://www.linkedin.com/in/") or li.startswith("https://linkedin.com/in/"):
            continue
        first_name = c["name"].split()[0]
        checked += 1
        li_url = pdl_enrich_contact(first_name, c["company"], pdl_key)
        if li_url:
            save_linkedin(c["id"], li_url)
            found += 1
    return found, checked


# ---------------------------------------------------------------------------
# Serper.dev — Google search for LinkedIn profile URLs
# ---------------------------------------------------------------------------

def _is_real_linkedin_url(url: str) -> bool:
    return url.startswith("https://www.linkedin.com/in/") or url.startswith("https://linkedin.com/in/")


def serper_find_linkedin(first_name: str, company: str, serper_key: str) -> str | None:
    """Search Google via Serper for a LinkedIn profile URL. Returns the URL or None."""
    query = f'site:linkedin.com/in "{first_name}" "{company}"'
    req = Request(
        "https://google.serper.dev/search",
        data=json.dumps({"q": query, "num": 3}).encode(),
        headers={
            "X-API-KEY": serper_key,
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read())
        for result in data.get("organic", []):
            link = result.get("link", "")
            if "linkedin.com/in/" in link:
                # Normalise to https://www.linkedin.com/in/username
                return link.split("?")[0].rstrip("/")
    except Exception:
        pass
    return None


def enrich_all_with_serper(serper_key: str) -> tuple[int, int]:
    """Find real LinkedIn URLs for all contacts missing them via Serper. Returns (found, checked)."""
    contacts = supabase.table("contacts").select("id,name,company,linkedin").execute().data
    found = 0
    checked = 0
    for c in contacts:
        li = c.get("linkedin", "") or ""
        if _is_real_linkedin_url(li):
            continue
        first_name = c["name"].split()[0]
        checked += 1
        li_url = serper_find_linkedin(first_name, c["company"], serper_key)
        if li_url:
            save_linkedin(c["id"], li_url)
            found += 1
    return found, checked


def add_contact(name, role, company, stage="", linkedin="", notes=""):
    supabase.table("contacts").insert({
        "name": name, "role": role, "company": company,
        "stage": stage, "linkedin": linkedin, "notes": notes,
        "status": "prospect",
        "created_at": datetime.utcnow().isoformat(),
        "updated_at": datetime.utcnow().isoformat(),
    }).execute()


def get_stats():
    data = supabase.table("contacts").select("status").execute().data
    counts = {}
    for row in data:
        s = row["status"]
        counts[s] = counts.get(s, 0) + 1
    return counts, len(data)

# ---------------------------------------------------------------------------
# Relevance scoring — single batch Groq call
# ---------------------------------------------------------------------------

def _score_batch(contacts_batch: list, offset: int) -> list:
    """Score a batch of contacts. offset = starting index for 1-based numbering."""
    contact_list = "\n".join(
        f'{offset + i + 1}. {c["name"]} — {c["role"]} at {c["company"]} ({c["stage"] or "unknown stage"})'
        + (f' | notes: {c["notes"]}' if c.get("notes") else "")
        for i, c in enumerate(contacts_batch)
    )

    prompt = f"""You are helping score LinkedIn contacts for relevance to a specific person.

About the person doing outreach:
{ALEX_PROFILE}

He wants to learn from people with hands-on experience in content marketing, SEO, product marketing, PLG, and demand generation at early-stage SaaS companies.

Score each contact from 1–10 on how valuable a conversation with them would be for Alex.

Contacts:
{contact_list}

Return ONLY a JSON array. No explanation, no markdown. Use the contact number as the id.
Example: [{{"id": 1, "score": 8}}, {{"id": 2, "score": 4}}]"""

    client = get_groq()
    response = client.chat.completions.create(
        model="openai/gpt-oss-120b",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.2,
        max_tokens=4096,
    )

    raw = response.choices[0].message.content.strip()

    # Greedy match — captures the full array, not just up to first ]
    match = re.search(r'\[.*\]', raw, re.DOTALL)
    if match:
        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            pass

    # Fallback: response was truncated — extract all complete objects via regex
    objects = re.findall(r'\{"id"\s*:\s*(\d+)\s*,\s*"score"\s*:\s*(\d+)\}', raw)
    if objects:
        return [{"id": int(i), "score": int(s)} for i, s in objects]

    raise ValueError(f"Could not parse scores from response. Got:\n{raw[:300]}")


def score_all_contacts():
    all_contacts = supabase.table("contacts").select("id,name,role,company,stage,notes").execute().data
    BATCH = 50
    total_scored = 0

    for batch_start in range(0, len(all_contacts), BATCH):
        batch = all_contacts[batch_start:batch_start + BATCH]
        scores = _score_batch(batch, offset=batch_start)

        for item in scores:
            idx = item["id"] - 1  # convert 1-based back to 0-based overall index
            if 0 <= idx < len(all_contacts):
                contact_id = all_contacts[idx]["id"]
                supabase.table("contacts").update({
                    "relevance_score": item["score"]
                }).eq("id", contact_id).execute()
                total_scored += 1

    return total_scored

# ---------------------------------------------------------------------------
# Message generation — Groq openai/gpt-oss-120b
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """\
You are Alex Rivera. You write LinkedIn DMs the way a real person texts a colleague - short, direct, a little casual, no fluff.

Your situation: You're building the marketing function from scratch at Acme, an early-stage B2B SaaS company. \
You're reaching out to learn from people who've done it before - not to pitch anything, not to "collaborate", \
just to have a real conversation about what actually works.

Your voice:
- Curious and direct, not eager or salesy
- Short sentences. You don't over-explain.
- You sound like someone who's busy but genuinely interested
- You never say: "I hope this finds you well", "pick your brain", "circle back", "touch base", \
"I'd love to connect", "passionate about", "synergy", "let me know if you're open to it"
- You don't hedge every sentence with "would love to" or "if possible"
- NEVER use emdashes or endashes (the characters — or –). Use regular hyphens (-) or commas instead.

Message structure (3 short paragraphs, total under 100 words):
1. One specific observation about their role or company, something that shows you actually looked
2. Your honest context - what you're doing, what you're trying to figure out, why their perspective is relevant
3. A direct, low-friction ask - "Up for a 15-min chat?" not "Would you perhaps be open to a brief conversation?"

GOOD example:
---
Hey Marcus,

Noticed you built out the marketing function at Conveyor basically from scratch - that's exactly the stage I'm trying to learn from right now.

I'm doing something similar at Acme (early-stage B2B SaaS). Trying to figure out what's actually worth doing first vs. what just looks productive. Happy to share what I'm hearing from others too.

Up for a quick 15-min chat sometime?
---

BAD example (do not write like this):
---
Hey Marcus, thanks for connecting!

I've been learning from folks at Seed-stage SaaS companies about how the marketing and growth function works in practice - what's prioritized, how teams are structured, and what metrics matter most.

Given your role at Conveyor, I'd love to hear your take. Even a short 15-min chat would be incredibly helpful. Happy to share what I'm learning from these conversations too.

Let me know if you're open to it!
---

The bad example is too long, sounds templated, and ends with a weak non-question. Never write like that.

Output only the message. No subject line, no commentary, no quotation marks around it.\
"""

def generate_followup(contact: dict) -> str:
    first_name = contact["name"].split()[0]
    stage = contact["stage"] or "early-stage"
    notes = contact.get("notes", "").strip()
    notes_context = f"\nExtra context about them: {notes}" if notes else ""

    user_prompt = f"""\
Write a LinkedIn DM to {first_name}, who is {contact["role"]} at {contact["company"]} ({stage} SaaS).{notes_context}

Remember: under 100 words, 3 paragraphs, specific observation first, ends with a direct question.\
"""

    client = get_groq()
    response = client.chat.completions.create(
        model="openai/gpt-oss-120b",
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.9,
        max_tokens=4096,
    )
    msg = response.choices[0].message
    content = msg.content
    if not content:
        # openai/gpt-oss-120b is a reasoning model — the actual output may
        # land in the 'reasoning' field when max_tokens was too small for
        # both the chain-of-thought and the final answer.
        reasoning = getattr(msg, "reasoning", None) or ""
        if reasoning:
            # The reasoning often contains the draft message after the
            # thinking.  Extract the last coherent block as the message.
            content = reasoning.strip()
    if not content:
        raise ValueError("Model returned empty content — try again.")
    return content.strip()

# ---------------------------------------------------------------------------
# Score color helper
# ---------------------------------------------------------------------------

def score_color(score: int):
    if score >= 8:
        return "#22c55e", "#0a2a14"   # green
    if score >= 5:
        return "#f59e0b", "#2a1f00"   # amber
    return "#6b7280", "#1a1a2e"       # grey


# ═══════════════════════════════════════════════════════════════════════════
# SIDEBAR
# ═══════════════════════════════════════════════════════════════════════════

with st.sidebar:
    st.markdown(
        '<div class="page-title">🤝 <span class="accent">Outreach</span> Pipeline</div>',
        unsafe_allow_html=True,
    )
    st.caption("Manage contacts · Generate messages · Track progress")
    st.divider()

    # ── Filters ────────────────────────────────────────────────────────────
    st.markdown("##### Filters")
    status_filter = st.selectbox("Status", ["All"] + STATUSES, label_visibility="collapsed")
    stage_filter  = st.selectbox("Stage", ["All", "Seed", "Series A", "Series B"], label_visibility="collapsed")
    search_query  = st.text_input("🔍 Search", placeholder="name, company, role...", label_visibility="collapsed")
    sort_mode     = st.toggle("Sort by relevance", value=True)

    st.divider()

    # ── Actions ────────────────────────────────────────────────────────────
    st.markdown("##### Actions")
    if st.button("✨ Score contacts", use_container_width=True, help="AI-rank contacts by relevance"):
        with st.spinner("Scoring with AI..."):
            try:
                n = score_all_contacts()
                st.success(f"Scored {n} contacts!")
                st.rerun()
            except Exception as e:
                st.error(f"Error: {e}")

    if st.button("🔗 Find LinkedIn (Serper)", use_container_width=True, help="Auto-find LinkedIn profiles via Google"):
        serper_key = st.secrets.get("SERPER_API_KEY", "")
        if not serper_key:
            st.error("Add SERPER_API_KEY to secrets.")
        else:
            with st.spinner("Searching..."):
                try:
                    found, checked = enrich_all_with_serper(serper_key)
                    st.success(f"Found {found}/{checked} profiles!")
                    st.rerun()
                except Exception as e:
                    st.error(f"Error: {e}")

    if st.button("🔗 Enrich LinkedIn (PDL)", use_container_width=True, help="Fetch LinkedIn via People Data Labs"):
        pdl_key = st.secrets.get("PDL_API_KEY", "")
        if not pdl_key:
            st.error("Add PDL_API_KEY to secrets.")
        else:
            with st.spinner("Enriching..."):
                try:
                    found, checked = enrich_all_with_pdl(pdl_key)
                    st.success(f"Found {found}/{checked} URLs!")
                    st.rerun()
                except Exception as e:
                    st.error(f"Error: {e}")

    st.divider()

    # ── Selection / Group creation ─────────────────────────────────────────
    selected_ids = [
        int(k.replace("sel_", ""))
        for k, v in st.session_state.items()
        if k.startswith("sel_") and v
    ]
    if selected_ids:
        st.markdown(f"##### {len(selected_ids)} selected")
        group_name = st.text_input("Group name", placeholder="e.g. Top prospects", key="new_group_name")
        if st.button("➕ Create group", type="primary", use_container_width=True):
            if group_name.strip():
                gid = create_group(group_name.strip())
                add_contacts_to_group(selected_ids, gid)
                for k in list(st.session_state.keys()):
                    if k.startswith("sel_"):
                        st.session_state[k] = False
                st.success(f"Group '{group_name}' created!")
                st.rerun()
            else:
                st.error("Enter a group name.")
        if st.button("Clear selection", use_container_width=True):
            for k in list(st.session_state.keys()):
                if k.startswith("sel_"):
                    st.session_state[k] = False
            st.rerun()
        st.divider()

    # ── Add contact ────────────────────────────────────────────────────────
    with st.expander("➕ Add contact"):
        with st.form("add_contact_form"):
            name    = st.text_input("Full name *")
            role    = st.text_input("Role *")
            company = st.text_input("Company *")
            stage   = st.selectbox("Stage", ["", "Seed", "Series A", "Series B"])
            linkedin = st.text_input("LinkedIn URL")
            notes   = st.text_input("Notes")
            if st.form_submit_button("Add", type="primary"):
                if name and role and company:
                    add_contact(name, role, company, stage, linkedin, notes)
                    st.success(f"Added {name}!")
                    st.rerun()
                else:
                    st.error("Name, role, and company required.")


# ═══════════════════════════════════════════════════════════════════════════
# MAIN CONTENT — Dashboard overview
# ═══════════════════════════════════════════════════════════════════════════

stats, total = get_stats()

st.markdown(
    '<div class="page-title">📊 Pipeline <span class="accent">Overview</span></div>',
    unsafe_allow_html=True,
)

# ── Stat cards ─────────────────────────────────────────────────────────────
cols = st.columns(6)
stat_items = [
    ("Total",     total,                        "#e0e0f0"),
    ("Requested", stats.get("requested", 0),    STATUS_COLOR["requested"][0]),
    ("Connected", stats.get("connected", 0),    STATUS_COLOR["connected"][0]),
    ("Messaged",  stats.get("messaged", 0),     STATUS_COLOR["messaged"][0]),
    ("Replied",   stats.get("replied", 0),      STATUS_COLOR["replied"][0]),
    ("Meeting",   stats.get("meeting", 0),      STATUS_COLOR["meeting"][0]),
]
for col, (label, val, color) in zip(cols, stat_items):
    col.markdown(
        f'<div class="stat-card">'
        f'<div class="value" style="color:{color}">{val}</div>'
        f'<div class="label">{label}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

# ── Funnel bar (single stacked bar replacing the messy per-status bars) ───
if total > 0:
    segments_html = ""
    legend_html = ""
    for s in FUNNEL_ORDER:
        count = stats.get(s, 0)
        pct = (count / total) * 100
        fg, _ = STATUS_COLOR[s]
        if pct > 0:
            segments_html += f'<div class="seg" style="width:{pct}%;background:{fg}" title="{s}: {count}"></div>'
        legend_html += (
            f'<div class="item">'
            f'<span class="dot" style="background:{fg}"></span>'
            f'{STATUS_EMOJI[s]} {s} <b style="color:{fg}">{count}</b>'
            f'</div>'
        )

    st.markdown(
        f'<div class="funnel-bar">{segments_html}</div>'
        f'<div class="funnel-legend">{legend_html}</div>',
        unsafe_allow_html=True,
    )

st.markdown("<br>", unsafe_allow_html=True)

# ═══════════════════════════════════════════════════════════════════════════
# PIPELINE — contact cards
# ═══════════════════════════════════════════════════════════════════════════

status_val = None if status_filter == "All" else status_filter
stage_val  = None if stage_filter  == "All" else stage_filter
search_val = search_query.strip() or None

contacts = get_contacts(status=status_val, stage=stage_val, search=search_val, sort_by_score=sort_mode)

st.markdown(
    f'<div class="page-title">Pipeline <span class="accent">{len(contacts)}</span></div>'
    f'<div class="page-subtitle">{"Sorted by AI relevance" if sort_mode else "Sorted by company"}</div>',
    unsafe_allow_html=True,
)

tab_company, tab_score, tab_groups = st.tabs(["🏢 By Company", "★ By Score", "👥 Groups"])


# ── Render a single contact card ──────────────────────────────────────────

def render_contact_card(c: dict, tab_key: str):
    """Render a single contact expander with actions — clean layout."""
    status   = c["status"]
    fg, bg   = STATUS_COLOR.get(status, ("#888", "#111"))
    emoji    = STATUS_EMOJI.get(status, "")
    score    = c.get("relevance_score") or 0
    sfg, sbg = score_color(score)

    sel_key = f"sel_{c['id']}"
    if sel_key not in st.session_state:
        st.session_state[sel_key] = False

    # Top row: checkbox + expander label + quick-delete
    chk_col, main_col, del_col = st.columns([0.03, 0.90, 0.07])
    with chk_col:
        st.session_state[sel_key] = st.checkbox("", value=st.session_state[sel_key],
                                                  key=f"chkbox_{tab_key}_{c['id']}",
                                                  label_visibility="collapsed")
    with del_col:
        if st.button("🗑", key=f"del_{tab_key}_{c['id']}", help="Delete"):
            delete_contact(c["id"])
            st.session_state.pop(f"msg_{c['id']}", None)
            st.session_state.pop(sel_key, None)
            st.rerun()

    with main_col:
        # Build compact label
        score_tag = f"  ★ {score}" if score > 0 else ""
        with st.expander(
            f"{emoji}  **{c['name']}** — {c['role']} @ {c['company']}{score_tag}",
            expanded=False,
        ):
            # ── Two-column layout inside card ──
            info_col, action_col = st.columns([3, 2])

            with info_col:
                # Status + score badges
                badges = (
                    f'<span class="badge" style="background:{bg};color:{fg};border:1px solid {fg}">'
                    f'{emoji} {status}</span>'
                )
                if score > 0:
                    badges += (
                        f'&nbsp;&nbsp;<span class="score-pill" style="background:{sbg};color:{sfg};'
                        f'border:1px solid {sfg}">★ {score}/10</span>'
                    )
                st.markdown(badges, unsafe_allow_html=True)

                # LinkedIn
                li_url = c.get("linkedin", "")
                is_real = li_url.startswith("https://www.linkedin.com/in/") if li_url else False
                if is_real:
                    st.markdown(f"[🔗 LinkedIn Profile]({li_url})")
                elif li_url:
                    st.markdown(f"[🔍 Google Search]({li_url})")

                new_li = st.text_input(
                    "LinkedIn URL", value=li_url if is_real else "",
                    key=f"li_{tab_key}_{c['id']}", placeholder="https://linkedin.com/in/...",
                    label_visibility="collapsed",
                )
                if st.button("Save URL", key=f"saveli_{tab_key}_{c['id']}"):
                    if new_li.strip().startswith("https://www.linkedin.com/in/") or new_li.strip().startswith("https://linkedin.com/in/"):
                        save_linkedin(c["id"], new_li.strip())
                        st.success("Saved!")
                        st.rerun()
                    elif new_li.strip():
                        st.error("Must be linkedin.com/in/ URL")

                new_note = st.text_input(
                    "Notes", value=c.get("notes", "") or "",
                    key=f"note_{tab_key}_{c['id']}", placeholder="Add a note...",
                    label_visibility="collapsed",
                )
                if st.button("Save note", key=f"savenote_{tab_key}_{c['id']}"):
                    add_note(c["id"], new_note)
                    st.success("Saved!")
                    st.rerun()

            with action_col:
                st.markdown("**Move to:**")
                status_idx = STATUSES.index(status) if status in STATUSES else 0
                forward_statuses = [s for s in STATUSES[status_idx + 1:] if s != "skip"]
                next_buttons = forward_statuses[:2]

                for ns in next_buttons:
                    if st.button(f"{STATUS_EMOJI[ns]} {ns}", key=f"next_{tab_key}_{c['id']}_{ns}",
                                 type="primary", use_container_width=True):
                        update_status(c["id"], ns)
                        st.rerun()

                if forward_statuses:
                    chosen = st.selectbox(
                        "Jump to:", forward_statuses,
                        key=f"status_{tab_key}_{c['id']}",
                        label_visibility="collapsed",
                    )
                    if st.button("Apply", key=f"apply_{tab_key}_{c['id']}", use_container_width=True):
                        update_status(c["id"], chosen)
                        st.rerun()

                if st.button("⏭️ Skip", key=f"skip_{tab_key}_{c['id']}", use_container_width=True):
                    update_status(c["id"], "skip")
                    st.rerun()

            # ── Generate button ────────────────────────────────────────────
            def _trigger_gen(cid=c["id"]):
                st.session_state[f"gen_trigger_{cid}"] = True

            st.button(
                "✨ Generate message", key=f"genmsg_{tab_key}_{c['id']}",
                use_container_width=True, on_click=_trigger_gen,
            )

    # ── Generation runs OUTSIDE the expander ──
    msg_state_key = f"msg_{c['id']}"
    err_state_key = f"msgerr_{c['id']}"

    if st.session_state.pop(f"gen_trigger_{c['id']}", False):
        with st.spinner("Writing message..."):
            try:
                st.session_state[msg_state_key] = generate_followup(c)
                st.session_state.pop(err_state_key, None)
            except Exception as e:
                st.session_state[err_state_key] = str(e)

    if err_state_key in st.session_state:
        st.error(f"Error: {st.session_state[err_state_key]}")

    if msg_state_key in st.session_state:
        st.text_area(
            f"Message for {c['name'].split()[0]}:",
            value=st.session_state[msg_state_key],
            height=180,
            key=f"msgtext_{tab_key}_{c['id']}",
        )


# ═══════════════════════════════════════════════════════════════════════════
# Tab 1: By Company
# ═══════════════════════════════════════════════════════════════════════════

with tab_company:
    if not contacts:
        st.info("No contacts match the current filters.")
    else:
        if sort_mode:
            seen = {}
            for c in contacts:
                seen.setdefault(c["company"], []).append(c)
            groups = list(seen.items())
        else:
            groups = [(co, list(grp)) for co, grp in groupby(contacts, key=lambda c: c["company"])]

        for company, members in groups:
            stage_tag  = members[0].get("stage", "")
            top_score  = max((m.get("relevance_score") or 0) for m in members)
            fg_s, bg_s = score_color(top_score)
            score_html = (
                f'&nbsp;<span class="score-pill" style="background:{bg_s};color:{fg_s};'
                f'border:1px solid {fg_s}">★ {top_score}/10</span>'
            ) if top_score > 0 else ""

            st.markdown(
                f'<div class="section-header">'
                f'🏢 {company}'
                f'{" &nbsp;<span style=\'font-size:0.72rem;color:#666\'>" + stage_tag + "</span>" if stage_tag else ""}'
                f'{score_html}'
                f'<span class="meta">{len(members)} contact{"s" if len(members) > 1 else ""}</span>'
                f'</div>',
                unsafe_allow_html=True,
            )
            for c in members:
                render_contact_card(c, tab_key="co")


# ═══════════════════════════════════════════════════════════════════════════
# Tab 2: By Relevance Score
# ═══════════════════════════════════════════════════════════════════════════

with tab_score:
    if not contacts:
        st.info("No contacts match the current filters.")
    else:
        score_bands = [
            ("🟢 High relevance (8-10)", lambda c: (c.get("relevance_score") or 0) >= 8,  "#22c55e"),
            ("🟡 Medium relevance (5-7)", lambda c: 5 <= (c.get("relevance_score") or 0) <= 7, "#f59e0b"),
            ("🔴 Lower relevance (1-4)", lambda c: 1 <= (c.get("relevance_score") or 0) <= 4,  "#ef4444"),
            ("⚪ Not yet scored",         lambda c: (c.get("relevance_score") or 0) == 0,  "#6b7280"),
        ]

        for label, predicate, band_color in score_bands:
            band_contacts = [c for c in contacts if predicate(c)]
            if not band_contacts:
                continue

            st.markdown(
                f'<div class="section-header" style="border-left-color:{band_color}">'
                f'{label}'
                f'<span class="meta">{len(band_contacts)} contact{"s" if len(band_contacts) > 1 else ""}</span>'
                f'</div>',
                unsafe_allow_html=True,
            )
            for c in sorted(band_contacts, key=lambda x: x.get("relevance_score") or 0, reverse=True):
                render_contact_card(c, tab_key="sc")


# ═══════════════════════════════════════════════════════════════════════════
# Tab 3: Groups
# ═══════════════════════════════════════════════════════════════════════════

with tab_groups:
    all_groups = get_groups()

    if not all_groups:
        st.info("No groups yet. Select contacts and create a group from the sidebar.")
    else:
        for grp in all_groups:
            grp_contacts = get_group_contacts(grp["id"])

            col_h, col_del = st.columns([5, 1])
            with col_h:
                st.markdown(
                    f'<div class="section-header" style="border-left-color:#a855f7">'
                    f'👥 {grp["name"]}'
                    f'<span class="meta">{len(grp_contacts)} contact{"s" if len(grp_contacts) != 1 else ""}</span>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
            with col_del:
                if st.button("🗑️ Delete group", key=f"delgrp_{grp['id']}"):
                    delete_group(grp["id"])
                    st.rerun()

            if not grp_contacts:
                st.caption("No contacts in this group.")
                continue

            # Bulk generate
            bulk_key = f"bulk_{grp['id']}"
            if st.button(f"✨ Generate all {len(grp_contacts)} messages", key=f"genbulk_{grp['id']}", type="primary"):
                with st.spinner(f"Writing {len(grp_contacts)} messages..."):
                    messages = {}
                    for c in grp_contacts:
                        messages[c["id"]] = generate_followup(c)
                    st.session_state[bulk_key] = messages

            if bulk_key in st.session_state:
                st.markdown("**Generated messages:**")
                for c in grp_contacts:
                    msg = st.session_state[bulk_key].get(c["id"], "")
                    if msg:
                        st.markdown(f"**{c['name']}** — {c['role']} @ {c['company']}")
                        st.text_area("", value=msg, height=160, key=f"bulkmsg_{grp['id']}_{c['id']}")

            with st.expander(f"Manage contacts in {grp['name']}"):
                for c in grp_contacts:
                    status = c.get("status", "prospect")
                    emoji  = STATUS_EMOJI.get(status, "")
                    score  = c.get("relevance_score") or 0
                    rem_col, info_col = st.columns([1, 6])
                    with rem_col:
                        if st.button("✕", key=f"rem_{grp['id']}_{c['id']}", help="Remove from group"):
                            remove_from_group(c["id"], grp["id"])
                            st.rerun()
                    with info_col:
                        st.markdown(
                            f"{emoji} **{c['name']}** — {c['role']} @ {c['company']}"
                            + (f" · ★ {score}/10" if score else "")
                        )
