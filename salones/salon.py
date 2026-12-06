import io
import os
import re
import sqlite3
from datetime import date

import qrcode
from flask import (Blueprint, abort, current_app, flash, g, redirect, render_template, request, send_file,
                   url_for)
from werkzeug.security import generate_password_hash

from . import CLAVE_INICIAL, core
from .auth import login_required
from .db import get_db

bp = Blueprint("salon", __name__)

STAFF = ("admin", "recepcion")
LOGO_EXT = {"png", "jpg", "jpeg", "webp"}


def _int_o_none(v):
    v = (v or "").strip()
    return int(v) if v.isdigit() else None


def _cliente_o_404(client_id):
    c = get_db().execute("SELECT * FROM clients WHERE id=? AND salon_id=?", (client_id, g.salon_id)).fetchone()
    if not c:
        abort(404)
    return c


# ---------- Hoy ----------

@bp.route("/")
@login_required(*STAFF)
def hoy():
    cola = core.today_queue(get_db(), g.salon_id, core.today(), base_url=request.url_root.rstrip("/"))
    total = sum(len(v) for v in cola.values())
    return render_template("hoy.html", cola=cola, total=total)


@bp.route("/mensajes/<int:mid>/<estado>", methods=["POST"])
@login_required(*STAFF)
def marcar(mid, estado):
    try:
        core.mark_message(get_db(), g.salon_id, mid, estado)
    except ValueError:
        abort(404)
    if request.headers.get("X-Requested-With") == "fetch":
        return "", 204
    return redirect(url_for("salon.hoy"))


# ---------- clientes ----------

@bp.route("/clientes")
@login_required(*STAFF)
def clientes():
    q = request.args.get("q", "").strip()
    sql = "SELECT * FROM clients WHERE salon_id=?"
    args = [g.salon_id]
    if q:
        digitos = re.sub(r"\D", "", q)
        sql += " AND (name LIKE ? " + ("OR phone LIKE ?" if digitos else "") + ")"
        args.append(f"%{q}%")
        if digitos:
            args.append(f"%{digitos}%")
    filas = get_db().execute(sql + " ORDER BY name LIMIT 200", args).fetchall()
    return render_template("clientes.html", clientes=filas, q=q)


@bp.route("/clientes/nuevo", methods=["GET", "POST"])
@login_required(*STAFF)
def cliente_nuevo():
    if request.method == "POST":
        f = request.form
        try:
            cid, nuevo = core.register_client(
                get_db(), g.salon_id, f.get("name", ""), f.get("phone", ""),
                _int_o_none(f.get("bday_day")), _int_o_none(f.get("bday_month")), _int_o_none(f.get("bday_year")),
                bool(f.get("consent")),
            )
        except ValueError as e:
            flash(str(e), "error")
            return render_template("cliente_form.html", f=f), 400
        flash("Cliente registrado. Su cupón de bienvenida está en «Hoy»." if nuevo
              else "Ese número ya estaba registrado; se abrió su ficha.", "ok")
        return redirect(url_for("salon.cliente", client_id=cid))
    return render_template("cliente_form.html", f={})


@bp.route("/clientes/<int:client_id>", methods=["GET", "POST"])
@login_required(*STAFF)
def cliente(client_id):
    db = get_db()
    c = _cliente_o_404(client_id)
    if request.method == "POST":
        f = request.form
        try:
            fecha = date.fromisoformat(f.get("date") or core.today().isoformat())
            if fecha > core.today():
                raise ValueError("La fecha del servicio no puede ser futura.")
            core.record_visit(db, g.salon_id, c["id"], int(f.get("service_id", 0)), fecha,
                              _int_o_none(f.get("coupon_id")))
            flash("Servicio registrado. El recordatorio quedó programado.", "ok")
            return redirect(url_for("salon.cliente", client_id=c["id"]))
        except ValueError as e:
            flash(str(e) if "isoformat" not in str(e) else "Fecha no válida.", "error")
    servicios = db.execute("SELECT * FROM services WHERE salon_id=? AND active=1 ORDER BY name", (g.salon_id,)).fetchall()
    visitas = db.execute(
        "SELECT v.date, s.name AS servicio, k.code FROM visits v JOIN services s ON s.id=v.service_id "
        "LEFT JOIN coupons k ON k.id=v.coupon_id WHERE v.client_id=? AND v.salon_id=? ORDER BY v.date DESC, v.id DESC",
        (c["id"], g.salon_id),
    ).fetchall()
    proximo = db.execute(
        "SELECT m.due, s.name AS servicio FROM messages m LEFT JOIN services s ON s.id=m.service_id "
        "WHERE m.client_id=? AND m.salon_id=? AND m.kind='reminder' AND m.status='pendiente' ORDER BY m.due LIMIT 1",
        (c["id"], g.salon_id),
    ).fetchone()
    url_tarjeta = url_for("public.tarjeta", token=c["card_token"], _external=True)
    texto = f"¡Hola {c['name'].split()[0]}! Aquí está tu tarjeta de sellos de {g.salon['name']}: {url_tarjeta}"
    return render_template("cliente.html", c=c, servicios=servicios, visitas=visitas, proximo=proximo,
                           url_tarjeta=url_tarjeta, wa_tarjeta=core.wa_link(c["phone"], texto),
                           cupones=core.active_coupons(db, g.salon_id, c["id"]), hoy=core.today().isoformat())


# ---------- QR ----------

def _url_registro() -> str:
    return url_for("public.registro", slug=g.salon["slug"], _external=True)


@bp.route("/qr")
@login_required(*STAFF)
def qr():
    return render_template("qr.html", url=_url_registro())


@bp.route("/qr.png")
@login_required(*STAFF)
def qr_png():
    img = qrcode.make(_url_registro(), box_size=10, border=2)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return send_file(buf, mimetype="image/png")


# ---------- logo ----------

def logo_path(salon) -> str | None:
    if not salon["logo"]:
        return None
    ruta = os.path.join(current_app.config["INSTANCE"], "logos", salon["logo"])
    return ruta if os.path.exists(ruta) else None


@bp.route("/logo")
@login_required(*STAFF)
def logo():
    ruta = logo_path(g.salon)
    if not ruta:
        abort(404)
    return send_file(ruta)


# ---------- ajustes (solo dueño) ----------

@bp.route("/ajustes", methods=["GET", "POST"])
@login_required("admin")
def ajustes():
    db = get_db()
    if request.method == "POST":
        f = request.form
        try:
            nombre = f.get("name", "").strip()
            if not nombre:
                raise ValueError("Escriba el nombre del salón.")
            dias = int(f.get("birthday_days") or 7)
            if not 1 <= dias <= 60:
                raise ValueError("Los días de validez del cupón de cumpleaños deben estar entre 1 y 60.")
            servicio_cumple = f.get("birthday_service", "").strip() or "Lavado"
            meta = int(f.get("stamps_goal") or g.salon["stamps_goal"])
            if not 2 <= meta <= 50:
                raise ValueError("Los sellos para el premio deben estar entre 2 y 50.")
            dias_premio = int(f.get("reward_days") or g.salon["reward_days"])
            if not 1 <= dias_premio <= 365:
                raise ValueError("Los días de validez del premio deben estar entre 1 y 365.")
            servicio_premio = f.get("reward_service", "").strip() or g.salon["reward_service"]
            plantillas = {k: f.get(k, g.salon[k] if k == "tpl_reward" else "").strip()
                          for k in ("tpl_welcome", "tpl_reminder", "tpl_birthday", "tpl_reward")}
            if not all(plantillas.values()):
                raise ValueError("Los cuatro mensajes deben tener texto.")
            logo = g.salon["logo"]
            archivo = request.files.get("logo")
            if archivo and archivo.filename:
                ext = archivo.filename.rsplit(".", 1)[-1].lower() if "." in archivo.filename else ""
                if ext not in LOGO_EXT:
                    raise ValueError("El logo debe ser una imagen PNG, JPG o WEBP.")
                datos = archivo.read()
                if len(datos) > 1024 * 1024:
                    raise ValueError("El logo no puede pesar más de 1 MB.")
                carpeta = os.path.join(current_app.config["INSTANCE"], "logos")
                os.makedirs(carpeta, exist_ok=True)
                logo = f"{g.salon_id}.{ext}"
                for viejo in os.listdir(carpeta):
                    if viejo.split(".")[0] == str(g.salon_id):
                        os.remove(os.path.join(carpeta, viejo))
                with open(os.path.join(carpeta, logo), "wb") as out:
                    out.write(datos)
            db.execute(
                "UPDATE salons SET name=?, whatsapp=?, logo=?, birthday_service=?, birthday_days=?, "
                "tpl_welcome=?, tpl_reminder=?, tpl_birthday=?, tpl_reward=?, stamps_goal=?, reward_service=?, "
                "reward_days=? WHERE id=?",
                (nombre, core.normalize_phone(f.get("whatsapp", "")), logo, servicio_cumple, dias,
                 plantillas["tpl_welcome"], plantillas["tpl_reminder"], plantillas["tpl_birthday"],
                 plantillas["tpl_reward"], meta, servicio_premio, dias_premio, g.salon_id),
            )
            db.commit()
            flash("Ajustes guardados.", "ok")
            return redirect(url_for("salon.ajustes"))
        except ValueError as e:
            flash(str(e), "error")
            return render_template("ajustes.html", s=f), 400
    return render_template("ajustes.html", s=g.salon)


@bp.route("/servicios", methods=["GET", "POST"])
@login_required("admin")
def servicios():
    db = get_db()
    if request.method == "POST":
        f = request.form
        try:
            sid = _int_o_none(f.get("id"))
            dias = int(f.get("reminder_days") or 15)
            if sid:
                if not 1 <= dias <= 365 or not f.get("name", "").strip():
                    raise ValueError("Revise el nombre y los días (1 a 365).")
                cur = db.execute("UPDATE services SET name=?, reminder_days=?, active=? WHERE id=? AND salon_id=?",
                                 (f["name"].strip(), dias, 1 if f.get("active") else 0, sid, g.salon_id))
                if cur.rowcount == 0:
                    abort(404)
                db.commit()
            else:
                core.add_service(db, g.salon_id, f.get("name", ""), dias)
            flash("Servicio guardado.", "ok")
        except ValueError as e:
            flash(str(e), "error")
        return redirect(url_for("salon.servicios"))
    lista = db.execute("SELECT * FROM services WHERE salon_id=? ORDER BY active DESC, name", (g.salon_id,)).fetchall()
    return render_template("servicios.html", servicios=lista)


@bp.route("/usuarios", methods=["GET", "POST"])
@login_required("admin")
def usuarios():
    db = get_db()
    if request.method == "POST":
        f = request.form
        username = f.get("username", "").strip().lower()
        try:
            if not re.fullmatch(r"[a-z0-9._-]{3,30}", username):
                raise ValueError("El usuario debe tener de 3 a 30 letras o números, sin espacios ni acentos.")
            db.execute(
                "INSERT INTO users (salon_id, username, name, pass_hash, role, must_change) VALUES (?,?,?,?, 'recepcion', 1)",
                (g.salon_id, username, f.get("name", "").strip() or username, generate_password_hash(CLAVE_INICIAL)),
            )
            db.commit()
            flash(f"Usuario «{username}» creado. Entra con la clave «{CLAVE_INICIAL}» y se le pedirá cambiarla.", "ok")
        except sqlite3.IntegrityError:
            db.rollback()
            flash(f"El usuario «{username}» ya existe. Elija otro.", "error")
        except ValueError as e:
            flash(str(e), "error")
        return redirect(url_for("salon.usuarios"))
    lista = db.execute("SELECT * FROM users WHERE salon_id=? ORDER BY role, username", (g.salon_id,)).fetchall()
    return render_template("usuarios.html", usuarios=lista)


@bp.route("/usuarios/<int:uid>/activar", methods=["POST"])
@login_required("admin")
def usuario_activar(uid):
    db = get_db()
    if uid == g.user["id"]:
        abort(400)
    cur = db.execute("UPDATE users SET active = 1 - active WHERE id=? AND salon_id=? AND role='recepcion'",
                     (uid, g.salon_id))
    if cur.rowcount == 0:
        abort(404)
    db.commit()
    return redirect(url_for("salon.usuarios"))
