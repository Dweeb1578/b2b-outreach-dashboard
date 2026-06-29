# B2B Outreach Dashboard

A Streamlit dashboard for running B2B outreach end to end: import a list of
companies/contacts, group them, score each contact for relevance with an LLM, and
track outreach status — backed by Supabase (with a local SQLite path for early use).

## Features

- **Import** contacts from CSV (`sample_import.csv` shows the shape).
- **Group** contacts into campaigns / segments (`setup_groups.sql`).
- **Score** each contact 1–10 for how valuable a conversation would be, against a
  configurable profile (`ALEX_PROFILE` in `app.py` — edit it to describe *your*
  outreach goal).
- **Track** status per contact (to-do / sent / replied) in a clean dark-mode UI.
- **LinkedIn helpers** — build search URLs from names (`fix_linkedin_urls.py`).

## Setup

```bash
pip install -r requirements.txt
# add your secrets to .streamlit/secrets.toml:
#   SUPABASE_URL = "https://your-project.supabase.co"
#   SUPABASE_KEY = "your-anon-or-service-key"
#   GROQ_API_KEY = "your-groq-key"
streamlit run app.py
```

Create the Supabase tables with `setup_supabase.sql` and `setup_groups.sql` in the
Supabase SQL editor. The migration helper (`migrate.py`) reads `SUPABASE_URL` /
`SUPABASE_KEY` from the environment — nothing is hardcoded.

> Bring your own data — no contact lists or databases are committed to this repo.
