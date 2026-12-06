import re
from datetime import date, timedelta

import pytest

from salones import core


def test_init_db_crea_tablas(conn):
    tablas = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"salons", "users", "clients", "services", "visits", "coupons", "messages"} <= tablas


# ---------- Task 2: teléfonos, enlaces y mensajes ----------

@pytest.mark.parametrize("raw, esperado", [
    ("809-555-1234", "+18095551234"),
    ("(829) 555 1234", "+18295551234"),
    ("+1 849 555 1234", "+18495551234"),
    ("18095551234", "+18095551234"),
])
def test_normalize_phone(raw, esperado):
    assert core.normalize_phone(raw) == esperado


@pytest.mark.parametrize("raw", ["123", "", "abc", "555-1234"])
def test_normalize_phone_invalido(raw):
    with pytest.raises(ValueError):
        core.normalize_phone(raw)


def test_wa_link():
    assert core.wa_link("+18095551234", "Hola Ana") == "https://wa.me/18095551234?text=Hola%20Ana"


def test_render_variables_ausentes():
    assert core.render("Hola {nombre} {x}", nombre="Ana") == "Hola Ana "


def test_render_llaves_raras_no_rompen():
    assert core.render("Hola {nombre} {", nombre="Ana") == "Hola Ana {"


def test_new_code(conn):
    assert re.fullmatch(r"BELLA-\d{4}", core.new_code(conn, "Bella Nails"))
    assert re.fullmatch(r"SALON-\d{4}", core.new_code(conn, "Salón Élite"))


# ---------- Task 3: registro y cupón de bienvenida ----------

@pytest.fixture
def salon(conn):
    return core.create_salon(conn, "Bella Nails", "809-555-0000")


def _reg(conn, salon, phone="809-555-1234", **kw):
    datos = dict(name="Ana Pérez", phone=phone, bday_day=6, bday_month=12, bday_year=None, consent=True)
    datos.update(kw)
    return core.register_client(conn, salon, **datos)


def test_create_salon(conn, salon):
    s = conn.execute("SELECT * FROM salons WHERE id=?", (salon,)).fetchone()
    assert s["slug"] == "bella-nails"
    assert s["whatsapp"] == "+18095550000"
    assert "{cupon}" in s["tpl_welcome"]
    lavado = conn.execute("SELECT * FROM services WHERE salon_id=? AND name='Lavado'", (salon,)).fetchone()
    assert lavado["reminder_days"] == 15
    otro = core.create_salon(conn, "Bella Nails", "809-555-0001")
    assert conn.execute("SELECT slug FROM salons WHERE id=?", (otro,)).fetchone()[0] != "bella-nails"


def test_registro_crea_cupon_y_mensaje(conn, salon):
    cid, nuevo = _reg(conn, salon)
    assert nuevo
    cupones = conn.execute("SELECT * FROM coupons WHERE client_id=?", (cid,)).fetchall()
    assert len(cupones) == 1
    assert (cupones[0]["kind"], cupones[0]["status"], cupones[0]["pct"]) == ("welcome", "vigente", 10)
    msgs = conn.execute("SELECT * FROM messages WHERE client_id=?", (cid,)).fetchall()
    assert len(msgs) == 1
    assert msgs[0]["kind"] == "welcome" and msgs[0]["status"] == "pendiente"
    assert msgs[0]["due"] == core.today().isoformat()
    assert msgs[0]["coupon_id"] == cupones[0]["id"]


def test_registro_duplicado(conn, salon):
    a, _ = _reg(conn, salon, phone="809-555-1234")
    b, nuevo = _reg(conn, salon, phone="+18095551234")
    assert a == b and not nuevo
    assert conn.execute("SELECT COUNT(*) FROM coupons WHERE client_id=?", (a,)).fetchone()[0] == 1


def test_mismo_telefono_otro_salon(conn, salon):
    otro = core.create_salon(conn, "Glam Studio", "829-555-0000")
    a, _ = _reg(conn, salon)
    b, nuevo = _reg(conn, otro)
    assert a != b and nuevo
    assert conn.execute("SELECT COUNT(*) FROM coupons WHERE client_id=?", (b,)).fetchone()[0] == 1


def test_registro_fecha_invalida(conn, salon):
    with pytest.raises(ValueError):
        _reg(conn, salon, bday_day=31, bday_month=2)


def test_registro_nombre_vacio(conn, salon):
    with pytest.raises(ValueError):
        _reg(conn, salon, name="   ")
