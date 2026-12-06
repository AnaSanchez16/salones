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
    assert client.get("/admin").status_code == 403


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
