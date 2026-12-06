import os
import sqlite3

from flask import current_app, g

SCHEMA = os.path.join(os.path.dirname(__file__), "schema.sql")


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    with open(SCHEMA, encoding="utf-8") as f:
        conn.executescript(f.read())
    conn.commit()
    migrate(conn)


# ---------- migración: tarjeta de sellos ----------

_COLUMNAS_NUEVAS = {
    "salons": [("stamps_goal", "INTEGER NOT NULL DEFAULT 10"),
               ("reward_service", "TEXT NOT NULL DEFAULT 'Manicura'"),
               ("reward_days", "INTEGER NOT NULL DEFAULT 30"),
               ("tpl_reward", "TEXT NOT NULL DEFAULT ''")],
    "clients": [("stamps", "INTEGER NOT NULL DEFAULT 0"), ("card_token", "TEXT")],
}
_CHECKS = {
    "coupons": ("('welcome', 'birthday')", "('welcome', 'birthday', 'reward')"),
    "messages": ("('welcome', 'reminder', 'birthday')", "('welcome', 'reminder', 'birthday', 'reward')"),
}


def _sql_tabla(conn, tabla):
    return conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (tabla,)).fetchone()[0]


def _columnas(conn, tabla):
    return {r[1] for r in conn.execute(f"PRAGMA table_info({tabla})")}


def needs_migration(conn: sqlite3.Connection) -> bool:
    if any(viejo in _sql_tabla(conn, t) and nuevo not in _sql_tabla(conn, t) for t, (viejo, nuevo) in _CHECKS.items()):
        return True
    if any(col not in _columnas(conn, t) for t, cols in _COLUMNAS_NUEVAS.items() for col, _ in cols):
        return True
    if conn.execute("SELECT 1 FROM clients WHERE card_token IS NULL LIMIT 1").fetchone():
        return True
    return bool(conn.execute("SELECT 1 FROM salons WHERE tpl_reward='' LIMIT 1").fetchone())


def migrate(conn: sqlite3.Connection) -> None:
    """Pone al día una base creada antes de la tarjeta de sellos. Se puede llamar las veces que sea."""
    import secrets

    from . import core

    for tabla, cols in _COLUMNAS_NUEVAS.items():
        for col, tipo in cols:
            if col not in _columnas(conn, tabla):
                conn.execute(f"ALTER TABLE {tabla} ADD COLUMN {col} {tipo}")
    conn.commit()

    # SQLite no permite cambiar un CHECK: se reconstruye la tabla con los mismos datos.
    pendientes = [(t, v, n) for t, (v, n) in _CHECKS.items() if n not in _sql_tabla(conn, t)]
    if pendientes:
        conn.execute("PRAGMA foreign_keys = OFF")
        try:
            with conn:
                for tabla, viejo, nuevo in pendientes:
                    sql = _sql_tabla(conn, tabla).replace(viejo, nuevo)
                    sql = sql.replace(f"CREATE TABLE {tabla}", f"CREATE TABLE {tabla}_nueva", 1)
                    conn.execute(sql)
                    conn.execute(f"INSERT INTO {tabla}_nueva SELECT * FROM {tabla}")
                    conn.execute(f"DROP TABLE {tabla}")
                    conn.execute(f"ALTER TABLE {tabla}_nueva RENAME TO {tabla}")
        finally:
            conn.execute("PRAGMA foreign_keys = ON")
        with open(SCHEMA, encoding="utf-8") as f:  # vuelve a crear los índices de las tablas reconstruidas
            conn.executescript(f.read())

    for (cid,) in conn.execute("SELECT id FROM clients WHERE card_token IS NULL").fetchall():
        conn.execute("UPDATE clients SET card_token=? WHERE id=?", (secrets.token_urlsafe(9), cid))
    conn.execute("UPDATE salons SET tpl_reward=? WHERE tpl_reward=''", (core.DEFAULT_TPL_REWARD,))
    conn.execute("UPDATE salons SET tpl_welcome=? WHERE tpl_welcome=?",
                 (core.DEFAULT_TPL_WELCOME, core.OLD_TPL_WELCOME))
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_clients_card ON clients (card_token)")
    conn.commit()


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE"])
    return g.db


def close_db(_exc=None) -> None:
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()
