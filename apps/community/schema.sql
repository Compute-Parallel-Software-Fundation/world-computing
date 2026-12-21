-- Base dédiée : aucune table d'inférence ou identité mTLS.
CREATE TABLE IF NOT EXISTS members (
    id uuid PRIMARY KEY,
    email text NOT NULL UNIQUE,
    handle text NOT NULL,
    password_hash text NOT NULL,
    country char(2),
    admin boolean NOT NULL DEFAULT false,
    suspended boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS member_handle ON members (lower(handle));
ALTER TABLE members ADD COLUMN IF NOT EXISTS verified_at timestamptz;
CREATE TABLE IF NOT EXISTS email_codes (
    recipient bytea PRIMARY KEY,
    digest bytea NOT NULL,
    sent_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS email_expiry ON email_codes(sent_at);
CREATE TABLE IF NOT EXISTS request_limits (
    bucket bytea PRIMARY KEY,
    hits integer NOT NULL,
    until_at timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS limit_expiry ON request_limits(until_at);

CREATE TABLE IF NOT EXISTS sessions (
    digest bytea PRIMARY KEY,
    owner uuid NOT NULL REFERENCES members ON DELETE CASCADE,
    expires_at timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS session_owner ON sessions(owner);

CREATE TABLE IF NOT EXISTS pairings (
    owner uuid PRIMARY KEY REFERENCES members ON DELETE CASCADE,
    digest bytea NOT NULL UNIQUE,
    label text NOT NULL,
    expires_at timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS machines (
    id uuid PRIMARY KEY,
    owner uuid NOT NULL REFERENCES members ON DELETE CASCADE,
    label text NOT NULL,
    digest bytea NOT NULL UNIQUE,
    last_seen timestamptz NOT NULL DEFAULT now(),
    cpu text NOT NULL,
    cores integer NOT NULL,
    ram_mib integer NOT NULL,
    cpu_percent real NOT NULL,
    available_mib integer NOT NULL,
    UNIQUE(owner, label)
);
CREATE TABLE IF NOT EXISTS cards (
    machine uuid NOT NULL REFERENCES machines ON DELETE CASCADE,
    slot integer NOT NULL,
    name text NOT NULL,
    total_mib integer NOT NULL,
    free_mib integer NOT NULL,
    usage_percent integer,
    temperature_c integer,
    power_w real,
    PRIMARY KEY(machine, slot)
);
