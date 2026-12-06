import os
import secrets
import shutil

from flask import Flask
from werkzeug.security import generate_password_hash

from . import db as dbmod

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLAVE_INICIAL = "cambiame123"


def _secret_key(instance: str) -> str:
    if os.environ.get("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    ruta = os.path.join(instance, "secret_key.txt")
    if os.path.exists(ruta):
        with open(ruta, encoding="utf-8") as f:
            return f.read().strip()
    key = secrets.token_hex(32)
    with open(ruta, "w", encoding="utf-8") as f:
        f.write(key)
    return key


def _bootstrap(path: str) -> None:
    conn = dbmod.connect(path)
    try:
        tablas = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if {"salons", "clients", "coupons", "messages"} <= tablas and dbmod.needs_migration(conn):
            conn.close()
            shutil.copy(path, path + ".antes_sellos")  # copia antes de actualizar la base
            conn = dbmod.connect(path)
        dbmod.init_db(conn)
        if not conn.execute("SELECT 1 FROM users WHERE role='superadmin'").fetchone():
            conn.execute(
                "INSERT INTO users (salon_id, username, name, pass_hash, role, must_change) "
                "VALUES (NULL, 'admin', 'Administradora', ?, 'superadmin', 1)",
                (generate_password_hash(CLAVE_INICIAL),),
            )
            conn.commit()
    finally:
        conn.close()


def create_app(config: dict | None = None) -> Flask:
    config = config or {}
    instance = config.get("INSTANCE") or os.path.join(BASE_DIR, "instance")
    os.makedirs(instance, exist_ok=True)

    app = Flask(__name__)
    app.config.update(
        DATABASE=os.path.join(instance, "salones.db"),
        INSTANCE=instance,
        MAX_CONTENT_LENGTH=2 * 1024 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
    )
    app.config.update(config)
    app.secret_key = _secret_key(instance)

    # Publicada detrás de Nginx/Caddy con HTTPS: respeta la dirección real (para que el QR use https).
    if app.config.get("BEHIND_PROXY") or os.environ.get("BEHIND_PROXY"):
        from werkzeug.middleware.proxy_fix import ProxyFix

        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
        app.config["SESSION_COOKIE_SECURE"] = True

    _bootstrap(app.config["DATABASE"])
    app.teardown_appcontext(dbmod.close_db)

    _register_blueprints(app)
    return app


def _register_blueprints(app: Flask) -> None:
    from importlib import import_module

    for name in ("auth", "admin", "salon", "public"):
        try:
            mod = import_module(f"salones.{name}")
        except ModuleNotFoundError as e:
            if e.name == f"salones.{name}":
                continue
            raise
        app.register_blueprint(mod.bp)
