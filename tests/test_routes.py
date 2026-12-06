import pytest
from werkzeug.security import generate_password_hash

from salones import core
from salones.db import connect


def _db(app):
    return connect(app.config["DATABASE"])


def _usuario(app, username, role, salon_id=None, clave="clave-segura-1", must_change=0):
    conn = _db(app)
    conn.execute(
        "INSERT INTO users (salon_id, username, name, pass_hash, role, must_change) VALUES (?,?,?,?,?,?)",
        (salon_id, username, username.title(), generate_password_hash(clave), role, must_change),
    )
    conn.commit()
    conn.close()


def _salon(app, name="Bella Nails", phone="809-555-0000"):
    conn = _db(app)
    sid = core.create_salon(conn, name, phone)
    conn.close()
    return sid


def _login(client, username, clave="clave-segura-1"):
    return client.post("/login", data={"username": username, "clave": clave}, follow_redirects=True)


# ---------- Task 6 ----------

def test_login_y_cambio_obligatorio(client):
    r = client.post("/login", data={"username": "admin", "clave": "cambiame123"})
    assert r.status_code == 302 and r.headers["Location"].endswith("/cambiar-clave")
    r = client.get("/admin")
    assert r.status_code == 302 and r.headers["Location"].endswith("/cambiar-clave")
    r = client.post("/cambiar-clave", data={"actual": "cambiame123", "nueva": "una-clave-nueva", "repetir": "una-clave-nueva"},
                    follow_redirects=True)
    assert r.status_code == 200
    assert client.get("/admin").status_code == 200


def test_cambio_clave_rechaza_corta_o_igual(client):
    client.post("/login", data={"username": "admin", "clave": "cambiame123"})
    r = client.post("/cambiar-clave", data={"actual": "cambiame123", "nueva": "corta", "repetir": "corta"})
    assert "al menos 8" in r.get_data(as_text=True)
    r = client.post("/cambiar-clave", data={"actual": "cambiame123", "nueva": "cambiame123", "repetir": "cambiame123"})
    assert "diferente" in r.get_data(as_text=True)


def test_login_incorrecto(client):
    r = _login(client, "admin", "mala")
    assert "Usuario o clave incorrectos" in r.get_data(as_text=True)


def test_bloqueo_5_intentos(app, client):
    _usuario(app, "ana", "superadmin")
    for _ in range(5):
        _login(client, "ana", "mala")
    r = _login(client, "ana")
    assert "bloqueado" in r.get_data(as_text=True).lower()


def test_recepcion_no_entra_a_admin(app, client):
    sid = _salon(app)
    _usuario(app, "rosa", "recepcion", sid)
    _login(client, "rosa")
    r = client.get("/admin")
    assert r.status_code == 302 and r.headers["Location"].endswith("/")
    assert "/admin" not in r.headers["Location"]


def test_superadmin_en_pantalla_de_salon_va_a_su_panel(app, client):
    _usuario(app, "ana", "superadmin")
    _login(client, "ana")
    r = client.get("/")
    assert r.status_code == 302 and r.headers["Location"].endswith("/admin")


def test_login_con_next_de_otra_area_no_da_forbidden(app, client):
    _usuario(app, "ana", "superadmin")
    r = client.post("/login?next=/", data={"username": "ana", "clave": "clave-segura-1"},
                    follow_redirects=True)
    assert r.status_code == 200 and "Forbidden" not in r.get_data(as_text=True)


def test_sin_sesion_redirige_a_login(client):
    r = client.get("/admin")
    assert r.status_code == 302 and "/login" in r.headers["Location"]


def test_salon_desactivado_no_entra(app, client):
    sid = _salon(app)
    _usuario(app, "rosa", "recepcion", sid)
    conn = _db(app)
    conn.execute("UPDATE salons SET active=0 WHERE id=?", (sid,))
    conn.commit()
    conn.close()
    r = _login(client, "rosa")
    assert "Este salón está desactivado" in r.get_data(as_text=True)


def test_admin_crea_salon_y_lo_desactiva(app, client):
    _usuario(app, "ana", "superadmin")
    _login(client, "ana")
    r = client.post("/admin/salones/nuevo", data={
        "name": "Glam Studio", "whatsapp": "829-555-0000",
        "admin_username": "glam", "admin_name": "Dueña Glam",
    }, follow_redirects=True)
    html = r.get_data(as_text=True)
    assert "Glam Studio" in html and "cambiame123" in html
    conn = _db(app)
    s = conn.execute("SELECT * FROM salons WHERE name='Glam Studio'").fetchone()
    u = conn.execute("SELECT * FROM users WHERE username='glam'").fetchone()
    conn.close()
    assert u["salon_id"] == s["id"] and u["role"] == "admin" and u["must_change"] == 1
    client.post(f"/admin/salones/{s['id']}/activar")
    conn = _db(app)
    assert conn.execute("SELECT active FROM salons WHERE id=?", (s["id"],)).fetchone()[0] == 0
    conn.close()


def test_admin_usuario_repetido(app, client):
    _usuario(app, "ana", "superadmin")
    _login(client, "ana")
    datos = {"name": "Glam", "whatsapp": "829-555-0000", "admin_username": "ana", "admin_name": "X"}
    r = client.post("/admin/salones/nuevo", data=datos)
    assert "ya existe" in r.get_data(as_text=True)


def test_aislamiento(app, client):
    a = _salon(app, "Bella Nails")
    b = _salon(app, "Glam Studio", "829-555-0000")
    conn = _db(app)
    cliente_b, _ = core.register_client(conn, b, "Luisa", "809-555-7777", None, None, None, True)
    conn.close()
    _usuario(app, "rosa", "recepcion", a)
    _login(client, "rosa")
    assert client.get(f"/clientes/{cliente_b}").status_code == 404


# ---------- Task 7: pantallas del salón y registro por QR ----------

def _slug(app, sid):
    conn = _db(app)
    s = conn.execute("SELECT slug FROM salons WHERE id=?", (sid,)).fetchone()[0]
    conn.close()
    return s


_otro_dia = core.today() + __import__("datetime").timedelta(days=100)
REG = {"name": "Carla Gómez", "phone": "829-555-4321", "bday_day": str(_otro_dia.day),
       "bday_month": str(_otro_dia.month), "consent": "1"}


def test_registro_publico(app, client):
    sid = _salon(app)
    assert client.get(f"/r/{_slug(app, sid)}").status_code == 200
    r = client.post(f"/r/{_slug(app, sid)}", data=REG, follow_redirects=True)
    assert r.status_code == 200 and "Listo" in r.get_data(as_text=True)
    conn = _db(app)
    c = conn.execute("SELECT * FROM clients WHERE salon_id=?", (sid,)).fetchone()
    assert c["phone"] == "+18295554321"
    assert conn.execute("SELECT COUNT(*) FROM coupons WHERE client_id=?", (c["id"],)).fetchone()[0] == 1
    conn.close()


def test_registro_salon_inactivo(app, client):
    sid = _salon(app)
    conn = _db(app)
    conn.execute("UPDATE salons SET active=0 WHERE id=?", (sid,))
    conn.commit()
    conn.close()
    r = client.get(f"/r/{_slug(app, sid)}")
    assert r.status_code == 404 and "no disponible" in r.get_data(as_text=True)
    assert client.get("/r/no-existe").status_code == 404


def test_registro_sin_consentimiento(app, client):
    sid = _salon(app)
    datos = dict(REG)
    datos.pop("consent")
    r = client.post(f"/r/{_slug(app, sid)}", data=datos)
    assert r.status_code == 400
    conn = _db(app)
    assert conn.execute("SELECT COUNT(*) FROM clients").fetchone()[0] == 0
    conn.close()


def test_registro_telefono_invalido(app, client):
    sid = _salon(app)
    r = client.post(f"/r/{_slug(app, sid)}", data=dict(REG, phone="123"))
    assert r.status_code == 400 and "no es válido" in r.get_data(as_text=True)


def test_hoy_muestra_bienvenida(app, client):
    sid = _salon(app)
    client.post(f"/r/{_slug(app, sid)}", data=REG)
    _usuario(app, "rosa", "recepcion", sid)
    _login(client, "rosa")
    html = client.get("/").get_data(as_text=True)
    assert "Carla Gómez" in html and "wa.me/18295554321" in html


def test_marcar_enviado_desde_hoy(app, client):
    sid = _salon(app)
    client.post(f"/r/{_slug(app, sid)}", data=REG)
    _usuario(app, "rosa", "recepcion", sid)
    _login(client, "rosa")
    conn = _db(app)
    mid = conn.execute("SELECT id FROM messages").fetchone()[0]
    conn.close()
    r = client.post(f"/mensajes/{mid}/enviado", follow_redirects=True)
    assert r.status_code == 200 and "Carla Gómez" not in r.get_data(as_text=True)


def test_registrar_servicio_desde_ficha(app, client):
    sid = _salon(app)
    client.post(f"/r/{_slug(app, sid)}", data=REG)
    _usuario(app, "rosa", "recepcion", sid)
    _login(client, "rosa")
    conn = _db(app)
    cid = conn.execute("SELECT id FROM clients").fetchone()[0]
    serv = conn.execute("SELECT id FROM services WHERE salon_id=?", (sid,)).fetchone()[0]
    cup = conn.execute("SELECT id FROM coupons WHERE client_id=?", (cid,)).fetchone()[0]
    conn.close()
    assert "Carla Gómez" in client.get(f"/clientes/{cid}").get_data(as_text=True)
    r = client.post(f"/clientes/{cid}", data={"service_id": serv, "date": core.today().isoformat(), "coupon_id": cup},
                    follow_redirects=True)
    assert r.status_code == 200
    conn = _db(app)
    assert conn.execute("SELECT COUNT(*) FROM visits WHERE client_id=?", (cid,)).fetchone()[0] == 1
    assert conn.execute("SELECT status FROM coupons WHERE id=?", (cup,)).fetchone()[0] == "canjeado"
    conn.close()


def test_recepcion_crea_cliente(app, client):
    sid = _salon(app)
    _usuario(app, "rosa", "recepcion", sid)
    _login(client, "rosa")
    r = client.post("/clientes/nuevo", data=dict(REG), follow_redirects=True)
    assert r.status_code == 200 and "Carla Gómez" in r.get_data(as_text=True)


def test_buscar_clientes(app, client):
    sid = _salon(app)
    client.post(f"/r/{_slug(app, sid)}", data=REG)
    _usuario(app, "rosa", "recepcion", sid)
    _login(client, "rosa")
    assert "Carla" in client.get("/clientes?q=carla").get_data(as_text=True)
    assert "Carla" in client.get("/clientes?q=4321").get_data(as_text=True)
    assert "Carla" not in client.get("/clientes?q=zzz").get_data(as_text=True)


def test_recepcion_no_entra_a_ajustes(app, client):
    sid = _salon(app)
    _usuario(app, "rosa", "recepcion", sid)
    _login(client, "rosa")
    assert client.get("/ajustes").status_code == 403
    assert client.get("/servicios").status_code == 403


def test_admin_salon_ajustes_y_servicios(app, client):
    sid = _salon(app)
    _usuario(app, "dueña", "admin", sid)
    _login(client, "dueña")
    r = client.post("/ajustes", data={
        "name": "Bella Nails RD", "whatsapp": "809-555-0000", "birthday_service": "Pedicure", "birthday_days": "10",
        "tpl_welcome": "Hola {nombre} {cupon}", "tpl_reminder": "Vuelve {nombre}", "tpl_birthday": "Feliz {nombre} {cupon}",
    }, follow_redirects=True)
    assert r.status_code == 200
    r = client.post("/servicios", data={"name": "Uñas acrílicas", "reminder_days": "15"}, follow_redirects=True)
    assert "Uñas acrílicas" in r.get_data(as_text=True)
    conn = _db(app)
    s = conn.execute("SELECT * FROM salons WHERE id=?", (sid,)).fetchone()
    assert (s["name"], s["birthday_service"], s["birthday_days"]) == ("Bella Nails RD", "Pedicure", 10)
    conn.close()


def test_admin_salon_crea_recepcionista(app, client):
    sid = _salon(app)
    _usuario(app, "dueña", "admin", sid)
    _login(client, "dueña")
    r = client.post("/usuarios", data={"username": "maria", "name": "María"}, follow_redirects=True)
    assert "maria" in r.get_data(as_text=True)
    conn = _db(app)
    u = conn.execute("SELECT * FROM users WHERE username='maria'").fetchone()
    assert u["salon_id"] == sid and u["role"] == "recepcion" and u["must_change"] == 1
    conn.close()


def test_qr(app, client):
    sid = _salon(app)
    _usuario(app, "rosa", "recepcion", sid)
    _login(client, "rosa")
    assert client.get("/qr").status_code == 200
    r = client.get("/qr.png")
    assert r.status_code == 200 and r.mimetype == "image/png"


def test_csrf_activo(app):
    app.config["WTF_CSRF_ENABLED"] = True
    c = app.test_client()
    assert c.post("/login", data={"username": "admin", "clave": "cambiame123"}).status_code == 400


def test_qr_https_detras_de_proxy(tmp_path):
    from salones import create_app
    app = create_app({"TESTING": True, "WTF_CSRF_ENABLED": False, "BEHIND_PROXY": True,
                      "DATABASE": str(tmp_path / "t.db"), "INSTANCE": str(tmp_path / "i")})
    sid = _salon(app)
    _usuario(app, "rosa", "recepcion", sid)
    c = app.test_client()
    _login(c, "rosa")
    html = c.get("/qr", headers={"X-Forwarded-Proto": "https", "X-Forwarded-Host": "salones.ejemplo.com"}).get_data(as_text=True)
    assert "https://salones.ejemplo.com/r/bella-nails" in html


# ---------- tarjeta de sellos ----------

def _clienta_con_sellos(app, sid, n):
    conn = _db(app)
    cid, _ = core.register_client(conn, sid, "Marta Gómez", "809-555-4321", None, None, None, True)
    serv = conn.execute("SELECT id FROM services WHERE salon_id=?", (sid,)).fetchone()["id"]
    for _ in range(n):
        core.record_visit(conn, sid, cid, serv, core.today(), None)
    token = conn.execute("SELECT card_token FROM clients WHERE id=?", (cid,)).fetchone()[0]
    conn.close()
    return cid, token


def test_tarjeta_publica_muestra_sellos(app, client):
    sid = _salon(app)
    _, token = _clienta_con_sellos(app, sid, 3)
    r = client.get(f"/t/{token}")
    html = r.get_data(as_text=True)
    assert r.status_code == 200 and "Bella Nails" in html and "3 de 10" in html and "Manicura" in html


def test_tarjeta_token_malo_404(client):
    assert client.get("/t/no-existe").status_code == 404


def test_tarjeta_salon_desactivado_404(app, client):
    sid = _salon(app)
    _, token = _clienta_con_sellos(app, sid, 1)
    conn = _db(app)
    conn.execute("UPDATE salons SET active=0 WHERE id=?", (sid,))
    conn.commit()
    conn.close()
    assert client.get(f"/t/{token}").status_code == 404


def test_tarjeta_qr_png(app, client):
    sid = _salon(app)
    _, token = _clienta_con_sellos(app, sid, 1)
    r = client.get(f"/t/{token}/qr.png")
    assert r.status_code == 200 and r.mimetype == "image/png"


def test_hoy_muestra_premio(app, client):
    sid = _salon(app)
    conn = _db(app)
    conn.execute("UPDATE salons SET stamps_goal=2 WHERE id=?", (sid,))
    conn.commit()
    conn.close()
    _, token = _clienta_con_sellos(app, sid, 2)
    _usuario(app, "dueno", "admin", sid)
    _login(client, "dueno")
    html = client.get("/").get_data(as_text=True)
    assert "Premios" in html and f"/t/{token}" in html


def test_ficha_muestra_sellos_y_enlace(app, client):
    sid = _salon(app)
    cid, token = _clienta_con_sellos(app, sid, 4)
    _usuario(app, "dueno", "admin", sid)
    _login(client, "dueno")
    html = client.get(f"/clientes/{cid}").get_data(as_text=True)
    assert "4 de 10" in html and f"/t/{token}" in html and "Enviar tarjeta por WhatsApp" in html


def test_ajustes_guarda_meta_y_premio(app, client):
    sid = _salon(app)
    _usuario(app, "dueno", "admin", sid)
    _login(client, "dueno")
    base = {"name": "Bella Nails", "whatsapp": "809-555-0000", "birthday_service": "Lavado", "birthday_days": "7",
            "tpl_welcome": "a", "tpl_reminder": "b", "tpl_birthday": "c", "tpl_reward": "d",
            "reward_service": "Pedicura", "reward_days": "20"}
    for malo in ("1", "51"):
        r = client.post("/ajustes", data={**base, "stamps_goal": malo})
        assert r.status_code == 400
    client.post("/ajustes", data={**base, "stamps_goal": "8"})
    s = _db(app).execute("SELECT * FROM salons WHERE id=?", (sid,)).fetchone()
    assert (s["stamps_goal"], s["reward_service"], s["reward_days"], s["tpl_reward"]) == (8, "Pedicura", 20, "d")
