CREATE TABLE IF NOT EXISTS salons (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    slug TEXT NOT NULL UNIQUE,
    whatsapp TEXT NOT NULL DEFAULT '',
    logo TEXT,
    active INTEGER NOT NULL DEFAULT 1,
    birthday_service TEXT NOT NULL DEFAULT 'Lavado',
    birthday_days INTEGER NOT NULL DEFAULT 7,
    welcome_pct INTEGER NOT NULL DEFAULT 10,
    birthday_pct INTEGER NOT NULL DEFAULT 10,
    tpl_welcome TEXT NOT NULL,
    tpl_reminder TEXT NOT NULL,
    tpl_birthday TEXT NOT NULL,
    stamps_goal INTEGER NOT NULL DEFAULT 10,
    reward_service TEXT NOT NULL DEFAULT 'Manicura',
    reward_days INTEGER NOT NULL DEFAULT 30,
    tpl_reward TEXT NOT NULL DEFAULT '',
    created TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    salon_id INTEGER REFERENCES salons(id),
    username TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    pass_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('superadmin', 'admin', 'recepcion')),
    must_change INTEGER NOT NULL DEFAULT 1,
    failed INTEGER NOT NULL DEFAULT 0,
    locked_until TEXT,
    active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS clients (
    id INTEGER PRIMARY KEY,
    salon_id INTEGER NOT NULL REFERENCES salons(id),
    name TEXT NOT NULL,
    phone TEXT NOT NULL,
    bday_day INTEGER,
    bday_month INTEGER,
    bday_year INTEGER,
    consent INTEGER NOT NULL DEFAULT 0,
    created TEXT NOT NULL,
    stamps INTEGER NOT NULL DEFAULT 0,
    card_token TEXT,
    UNIQUE (salon_id, phone)
);

CREATE TABLE IF NOT EXISTS services (
    id INTEGER PRIMARY KEY,
    salon_id INTEGER NOT NULL REFERENCES salons(id),
    name TEXT NOT NULL,
    reminder_days INTEGER NOT NULL DEFAULT 15,
    active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS visits (
    id INTEGER PRIMARY KEY,
    salon_id INTEGER NOT NULL REFERENCES salons(id),
    client_id INTEGER NOT NULL REFERENCES clients(id),
    service_id INTEGER NOT NULL REFERENCES services(id),
    date TEXT NOT NULL,
    coupon_id INTEGER REFERENCES coupons(id)
);

CREATE TABLE IF NOT EXISTS coupons (
    id INTEGER PRIMARY KEY,
    salon_id INTEGER NOT NULL REFERENCES salons(id),
    client_id INTEGER NOT NULL REFERENCES clients(id),
    kind TEXT NOT NULL CHECK (kind IN ('welcome', 'birthday', 'reward')),
    code TEXT NOT NULL UNIQUE,
    pct INTEGER NOT NULL,
    service_name TEXT,
    status TEXT NOT NULL DEFAULT 'vigente' CHECK (status IN ('vigente', 'canjeado', 'vencido')),
    issued TEXT NOT NULL,
    expires TEXT,
    visit_id INTEGER REFERENCES visits(id)
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY,
    salon_id INTEGER NOT NULL REFERENCES salons(id),
    client_id INTEGER NOT NULL REFERENCES clients(id),
    kind TEXT NOT NULL CHECK (kind IN ('welcome', 'reminder', 'birthday', 'reward')),
    due TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pendiente' CHECK (status IN ('pendiente', 'enviado', 'omitido', 'cancelado')),
    service_id INTEGER REFERENCES services(id),
    coupon_id INTEGER REFERENCES coupons(id),
    visit_id INTEGER REFERENCES visits(id),
    sent_at TEXT
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_birthday_once
    ON messages (client_id, due) WHERE kind = 'birthday';
CREATE INDEX IF NOT EXISTS ix_messages_queue ON messages (salon_id, status, due);
CREATE INDEX IF NOT EXISTS ix_clients_salon ON clients (salon_id);
