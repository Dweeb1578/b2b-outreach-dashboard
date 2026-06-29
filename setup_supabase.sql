-- Run this in your Supabase SQL editor (supabase.com → project → SQL Editor)

CREATE TABLE IF NOT EXISTS contacts (
    id          BIGSERIAL PRIMARY KEY,
    name        TEXT NOT NULL,
    role        TEXT NOT NULL,
    company     TEXT NOT NULL,
    stage       TEXT DEFAULT '',
    linkedin    TEXT DEFAULT '',
    status      TEXT DEFAULT 'prospect',
    notes       TEXT DEFAULT '',
    created_at  TIMESTAMPTZ DEFAULT NOW(),
    updated_at  TIMESTAMPTZ DEFAULT NOW()
);

-- Disable Row Level Security so the app can read/write freely
ALTER TABLE contacts DISABLE ROW LEVEL SECURITY;
