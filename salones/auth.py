import secrets
from datetime import datetime, timedelta
from functools import wraps

from flask import (Blueprint, abort, current_app, flash, g, redirect, render_template, request, session,
                   url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from . import CLAVE_INICIAL, core
from .db import get_db

bp = Blueprint("auth", __name__)

MAX_INTENTOS = 5
MINUTOS_BLOQUEO = 15


# ---------- protección CSRF sencilla ----------

def csrf_token() -> str:
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_urlsafe(32)
    return session["_csrf"]


@bp.app_context_processor
def _inyectar():
    return {"csrf_token": csrf_token, "usuario": g.get("user"), "salon_actual": g.get("salon")}


@bp.before_app_request
def _verificar_csrf():
    if request.method == "POST" and current_app.config.get("WTF_CSRF_ENABLED", True):
        enviado = request.form.get("_csrf") or request.headers.get("X-CSRF-Token")
        if not enviado or not secrets.compare_digest(enviado, session.get("_csrf", "")):
            abort(400, "La página caducó. Vuelva atrás, recárguela e inténtelo de nuevo.")


# ---------- sesión ----------

def _cargar_usuario():
    uid = session.get("uid")
    if not uid:
        return None
    db = get_db()
    u = db.execute("SELECT * FROM users WHERE id=? AND active=1", (uid,)).fetchone()
    if not u:
        session.clear()
        return None
    if u["salon_id"]:
        s = db.execute("SELECT * FROM salons WHERE id=?", (u["salon_id"],)).fetchone()
        if not s or not s["active"]:
            session.clear()
            return None
        g.salon = s
    g.user = u
    g.salon_id = u["salon_id"]
    return u


def login_required(*roles):
    def deco(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            u = _cargar_usuario()
            if not u:
                return redirect(url_for("auth.login", next=request.path))
            if u["must_change"] and request.endpoint not in ("auth.cambiar_clave", "auth.logout"):
                return redirect(url_for("auth.cambiar_clave"))
            if roles and u["role"] not in roles:
                # Pantalla de otra área (panel de administración ↔ salón): llevarlo a su inicio.
                if u["role"] == "superadmin" or "superadmin" in roles:
                    return redirect(_inicio(u))
                abort(403)
            return view(*args, **kwargs)
        return wrapper
    return deco


def _inicio(u) -> str:
    return url_for("admin.salones") if u["role"] == "superadmin" else "/"


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        db = get_db()
        username = request.form.get("username", "").strip().lower()
        clave = request.form.get("clave", "")
        u = db.execute("SELECT * FROM users WHERE username=? AND active=1", (username,)).fetchone()
        ahora = datetime.now(core.TZ)
        if u and u["locked_until"] and datetime.fromisoformat(u["locked_until"]) > ahora:
            flash(f"Usuario bloqueado por demasiados intentos. Espere {MINUTOS_BLOQUEO} minutos.", "error")
            return render_template("login.html"), 429
        if not u or not check_password_hash(u["pass_hash"], clave):
            if u:
                fallos = u["failed"] + 1
                bloqueo = (ahora + timedelta(minutes=MINUTOS_BLOQUEO)).isoformat() if fallos >= MAX_INTENTOS else None
                db.execute("UPDATE users SET failed=?, locked_until=? WHERE id=?",
                           (0 if bloqueo else fallos, bloqueo, u["id"]))
                db.commit()
            flash("Usuario o clave incorrectos.", "error")
            return render_template("login.html"), 401
        if u["salon_id"]:
            s = db.execute("SELECT active FROM salons WHERE id=?", (u["salon_id"],)).fetchone()
            if not s or not s["active"]:
                flash("Este salón está desactivado. Comuníquese con el administrador.", "error")
                return render_template("login.html"), 403
        db.execute("UPDATE users SET failed=0, locked_until=NULL WHERE id=?", (u["id"],))
        db.commit()
        session.clear()
        session["uid"] = u["id"]
        session.permanent = True
        if u["must_change"]:
            return redirect(url_for("auth.cambiar_clave"))
        destino = request.args.get("next", "")
        if not destino.startswith("/") or destino.startswith("//"):
            destino = _inicio(u)
        return redirect(destino)
    return render_template("login.html")


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("auth.login"))


@bp.route("/cambiar-clave", methods=["GET", "POST"])
@login_required()
def cambiar_clave():
    if request.method == "POST":
        u = g.user
        actual, nueva = request.form.get("actual", ""), request.form.get("nueva", "")
        if not check_password_hash(u["pass_hash"], actual):
            flash("La clave actual no es correcta.", "error")
        elif len(nueva) < 8:
            flash("La clave nueva debe tener al menos 8 caracteres.", "error")
        elif nueva != request.form.get("repetir", ""):
            flash("Las dos claves nuevas no coinciden.", "error")
        elif nueva in (actual, CLAVE_INICIAL):
            flash("La clave nueva debe ser diferente de la actual.", "error")
        else:
            db = get_db()
            db.execute("UPDATE users SET pass_hash=?, must_change=0 WHERE id=?", (generate_password_hash(nueva), u["id"]))
            db.commit()
            flash("Clave cambiada.", "ok")
            return redirect(_inicio(u))
    return render_template("cambiar_clave.html")
