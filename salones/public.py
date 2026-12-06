from flask import Blueprint, abort, flash, redirect, render_template, request, send_file, url_for

from . import core
from .db import get_db

bp = Blueprint("public", __name__)


def _salon_activo(slug):
    s = get_db().execute("SELECT * FROM salons WHERE slug=?", (slug,)).fetchone()
    return s if s and s["active"] else None


def _num(v):
    v = (v or "").strip()
    return int(v) if v.isdigit() else None


@bp.route("/r/<slug>", methods=["GET", "POST"])
def registro(slug):
    s = _salon_activo(slug)
    if not s:
        return render_template("no_disponible.html"), 404
    if request.method == "POST":
        f = request.form
        if not f.get("consent"):
            flash("Para recibir su cupón debe aceptar que el salón le escriba por WhatsApp.", "error")
            return render_template("registro.html", s=s, f=f), 400
        try:
            _, nuevo = core.register_client(get_db(), s["id"], f.get("name", ""), f.get("phone", ""),
                                            _num(f.get("bday_day")), _num(f.get("bday_month")), None, True)
        except ValueError as e:
            flash(str(e), "error")
            return render_template("registro.html", s=s, f=f), 400
        return redirect(url_for("public.listo", slug=slug, ya=0 if nuevo else 1))
    return render_template("registro.html", s=s, f={})


@bp.route("/r/<slug>/listo")
def listo(slug):
    s = _salon_activo(slug)
    if not s:
        return render_template("no_disponible.html"), 404
    return render_template("registro_ok.html", s=s, ya=request.args.get("ya") == "1")


def _tarjeta_o_404(token):
    info = core.card_info(get_db(), token)
    if not info or not info["salon"]["active"]:
        abort(404)
    return info


@bp.route("/t/<token>")
def tarjeta(token):
    info = _tarjeta_o_404(token)
    return render_template("tarjeta.html", **info, s=info["salon"],
                           nombre=info["client"]["name"].split()[0])


@bp.route("/t/<token>/qr.png")
def tarjeta_qr(token):
    import io

    import qrcode

    _tarjeta_o_404(token)
    img = qrcode.make(url_for("public.tarjeta", token=token, _external=True), box_size=8, border=2)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return send_file(buf, mimetype="image/png")


@bp.route("/r/<slug>/logo")
def logo(slug):
    from .salon import logo_path

    s = _salon_activo(slug)
    ruta = logo_path(s) if s else None
    if not ruta:
        abort(404)
    return send_file(ruta)
