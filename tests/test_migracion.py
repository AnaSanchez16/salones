import os
import sqlite3

from salones import create_app
from salones.db import connect, migrate, needs_migration

ESQUEMA_VIEJO = """
CREATE TABLE salons (id INTEGER PRIMARY KEY, name TEXT NOT NULL, slug TEXT NOT NULL UNIQUE,
    whatsapp TEXT NOT NULL DEFAULT '', logo TEXT, active INTEGER NOT NULL DEFAULT 1,
    birthday_service TEXT NOT NULL DEFAULT 'Lavado', birthday_days INTEGER NOT NULL DEFAULT 7,
    welcome_pct INTEGER NOT NULL DEFAULT 10, birthday_pct INTEGER NOT NULL DEFAULT 10,
    tpl_welcome TEXT NOT NULL, tpl_reminder TEXT NOT NULL, tpl_birthday TEXT NOT NULL, created TEXT NOT NULL);
CREATE TABLE users (id INTEGER PRIMARY KEY, salon_id INTEGER REFERENCES salons(id), username TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL, pass_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('superadmin', 'admin', 'recepcion')),
    must_change INTEGER NOT NULL DEFAULT 1, failed INTEGER NOT NULL DEFAULT 0, locked_until TEXT,
    active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE clients (id INTEGER PRIMARY KEY, salon_id INTEGER NOT NULL REFERENCES salons(id), name TEXT NOT NULL,
    phone TEXT NOT NULL, bday_day INTEGER, bday_month INTEGER, bday_year INTEGER,
    consent INTEGER NOT NULL DEFAULT 0, created TEXT NOT NULL, UNIQUE (salon_id, phone));
CREATE TABLE services (id INTEGER PRIMARY KEY, salon_id INTEGER NOT NULL REFERENCES salons(id), name TEXT NOT NULL,
    reminder_days INTEGER NOT NULL DEFAULT 15, active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE visits (id INTEGER PRIMARY KEY, salon_id INTEGER NOT NULL REFERENCES salons(id),
    client_id INTEGER NOT NULL REFERENCES clients(id), service_id INTEGER NOT NULL REFERENCES services(id),
    date TEXT NOT NULL, coupon_id INTEGER REFERENCES coupons(id));
CREATE TABLE coupons (id INTEGER PRIMARY KEY, salon_id INTEGER NOT NULL REFERENCES salons(id),
    client_id INTEGER NOT NULL REFERENCES clients(id), kind TEXT NOT NULL CHECK (kind IN ('welcome', 'birthday')),
    code TEXT NOT NULL UNIQUE, pct INTEGER NOT NULL, service_name TEXT,
    status TEXT NOT NULL DEFAULT 'vigente' CHECK (status IN ('vigente', 'canjeado', 'vencido')),
    issued TEXT NOT NULL, expires TEXT, visit_id INTEGER REFERENCES visits(id));
CREATE TABLE messages (id INTEGER PRIMARY KEY, salon_id INTEGER NOT NULL REFERENCES salons(id),
    client_id INTEGER NOT NULL REFERENCES clients(id),
    kind TEXT NOT NULL CHECK (kind IN ('welcome', 'reminder', 'birthday')), due TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pendiente' CHECK (status IN ('pendiente', 'enviado', 'omitido', 'cancelado')),
    service_id INTEGER REFERENCES services(id), coupon_id INTEGER REFERENCES coupons(id),
    visit_id INTEGER REFERENCES visits(id), sent_at TEXT);
CREATE UNIQUE INDEX ux_birthday_once ON messages (client_id, due) WHERE kind = 'birthday';
INSERT INTO salons (id, name, slug, tpl_welcome, tpl_reminder, tpl_birthday, created)
    VALUES (1, 'Luna', 'luna', 'hola', 'rec', 'cumple', '2026-01-01');
INSERT INTO clients (id, salon_id, name, phone, consent, created) VALUES (1, 1, 'Marta', '+18095550001', 1, '2026-01-01');
INSERT INTO clients (id, salon_id, name, phone, consent, created) VALUES (2, 1, 'Rosa', '+18095550002', 1, '2026-01-01');
INSERT INTO coupons (id, salon_id, client_id, kind, code, pct, issued) VALUES (1, 1, 1, 'welcome', 'LUNA-0001', 10, '2026-01-01');
INSERT INTO messages (salon_id, client_id, kind, due, coupon_id) VALUES (1, 1, 'welcome', '2026-01-01', 1);
"""


def test_bd_vieja_migra_sin_perder_datos(tmp_path):
    ruta = str(tmp_path / "salones.db")
    vieja = sqlite3.connect(ruta)
    vieja.executescript(ESQUEMA_VIEJO)
    vieja.close()

    create_app({"DATABASE": ruta, "INSTANCE": str(tmp_path), "TESTING": True})

    assert os.path.exists(ruta + ".antes_sellos")
    c = connect(ruta)
    assert c.execute("SELECT code FROM coupons").fetchone()["code"] == "LUNA-0001"
    assert c.execute("SELECT COUNT(*) FROM messages").fetchone()[0] == 1
    c.execute("INSERT INTO coupons (salon_id, client_id, kind, code, pct, issued) "
              "VALUES (1, 1, 'reward', 'LUNA-9999', 100, '2026-02-01')")
    c.execute("INSERT INTO messages (salon_id, client_id, kind, due) VALUES (1, 1, 'reward', '2026-02-01')")
    tokens = [r["card_token"] for r in c.execute("SELECT card_token FROM clients")]
    assert all(tokens) and len(set(tokens)) == 2
    s = c.execute("SELECT * FROM salons").fetchone()
    assert s["stamps_goal"] == 10 and s["reward_service"] == "Manicura" and s["reward_days"] == 30
    assert s["tpl_reward"]
    assert c.execute("SELECT stamps FROM clients WHERE id=1").fetchone()[0] == 0
    assert c.execute("PRAGMA foreign_key_check").fetchall() == []
    assert not needs_migration(c)


def test_migracion_idempotente(conn):
    assert not needs_migration(conn)
    migrate(conn)
    migrate(conn)
    assert not needs_migration(conn)
