import re
import sqlite3

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from werkzeug.security import generate_password_hash

from . import CLAVE_INICIAL, core
from .auth import login_required
from .db import get_db

bp = Blueprint("admin", __name__, url_prefix="/admin")


@bp.route("", strict_slashes=False)
@login_required("superadmin")
def salones():
    filas = get_db().execute(
        "SELECT s.*, "
        "(SELECT COUNT(*) FROM clients c WHERE c.salon_id=s.id) AS n_clientes, "
        "(SELECT COUNT(*) FROM visits v WHERE v.salon_id=s.id) AS n_visitas, "
        "(SELECT username FROM users u WHERE u.salon_id=s.id AND u.role='admin' ORDER BY u.id LIMIT 1) AS admin_user "
        "FROM salons s ORDER BY s.name"
    ).fetchall()
    return render_template("admin_salones.html", salones=filas)


@bp.route("/salones/nuevo", methods=["GET", "POST"])
@login_required("superadmin")
def nuevo_salon():
    if request.method == "POST":
        f = request.form
        username = f.get("admin_username", "").strip().lower()
        db = get_db()
        try:
            if not re.fullmatch(r"[a-z0-9._-]{3,30}", username):
                raise ValueError("El usuario debe tener de 3 a 30 letras o números, sin espacios.")
            if db.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
                raise ValueError(f"El usuario «{username}» ya existe. Elija otro.")
            sid = core.create_salon(db, f.get("name", ""), f.get("whatsapp", ""))
            db.execute(
                "INSERT INTO users (salon_id, username, name, pass_hash, role, must_change) VALUES (?,?,?,?, 'admin', 1)",
                (sid, username, f.get("admin_name", "").strip() or username, generate_password_hash(CLAVE_INICIAL)),
            )
            db.commit()
        except (ValueError, sqlite3.IntegrityError) as e:
            db.rollback()
            flash(str(e), "error")
            return render_template("admin_salon_form.html", f=f), 400
        flash(f"Salón creado. El dueño entra con el usuario «{username}» y la clave «{CLAVE_INICIAL}» "
              "(se le pedirá cambiarla).", "ok")
        return redirect(url_for("admin.salones"))
    return render_template("admin_salon_form.html", f={})


@bp.route("/salones/<int:salon_id>/activar", methods=["POST"])
@login_required("superadmin")
def activar(salon_id):
    db = get_db()
    s = db.execute("SELECT active, name FROM salons WHERE id=?", (salon_id,)).fetchone()
    if not s:
        abort(404)
    db.execute("UPDATE salons SET active=? WHERE id=?", (0 if s["active"] else 1, salon_id))
    db.commit()
    flash(f"{s['name']}: {'desactivado' if s['active'] else 'activado'}.", "ok")
    return redirect(url_for("admin.salones"))
