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


# ---------- Task 4: servicios, canje y recordatorios ----------

def _cliente(conn, salon, phone="809-555-1234", **kw):
    return _reg(conn, salon, phone=phone, **kw)[0]


def _welcome(conn, cid):
    return conn.execute("SELECT * FROM coupons WHERE client_id=? AND kind='welcome'", (cid,)).fetchone()


def test_visita_programa_recordatorio(conn, salon):
    cid = _cliente(conn, salon)
    sid = core.add_service(conn, salon, "Tinte", 20)
    vid = core.record_visit(conn, salon, cid, sid, date(2026, 12, 1), None)
    m = conn.execute("SELECT * FROM messages WHERE visit_id=?", (vid,)).fetchone()
    assert (m["kind"], m["status"], m["due"]) == ("reminder", "pendiente", "2026-12-21")
    assert m["service_id"] == sid


def test_add_service_por_defecto_15(conn, salon):
    sid = core.add_service(conn, salon, "Acrílicas")
    assert conn.execute("SELECT reminder_days FROM services WHERE id=?", (sid,)).fetchone()[0] == 15


def test_canje_cupon_bienvenida(conn, salon):
    cid = _cliente(conn, salon)
    sid = core.add_service(conn, salon, "Acrílicas", 15)
    cup = _welcome(conn, cid)
    vid = core.record_visit(conn, salon, cid, sid, date(2026, 12, 1), cup["id"])
    cup = _welcome(conn, cid)
    assert cup["status"] == "canjeado" and cup["visit_id"] == vid
    assert conn.execute("SELECT coupon_id FROM visits WHERE id=?", (vid,)).fetchone()[0] == cup["id"]


def test_bienvenida_vence_sin_usar(conn, salon):
    cid = _cliente(conn, salon)
    sid = core.add_service(conn, salon, "Acrílicas", 15)
    assert len(core.active_coupons(conn, salon, cid)) == 1
    core.record_visit(conn, salon, cid, sid, date(2026, 12, 1), None)
    assert _welcome(conn, cid)["status"] == "vencido"
    assert core.active_coupons(conn, salon, cid) == []


def test_cupon_no_se_usa_dos_veces(conn, salon):
    cid = _cliente(conn, salon)
    sid = core.add_service(conn, salon, "Acrílicas", 15)
    cup = _welcome(conn, cid)["id"]
    core.record_visit(conn, salon, cid, sid, date(2026, 12, 1), cup)
    with pytest.raises(ValueError):
        core.record_visit(conn, salon, cid, sid, date(2026, 12, 2), cup)


def test_cupon_de_otro_cliente(conn, salon):
    a = _cliente(conn, salon, phone="809-555-1111")
    b = _cliente(conn, salon, phone="809-555-2222")
    sid = core.add_service(conn, salon, "Acrílicas", 15)
    with pytest.raises(ValueError):
        core.record_visit(conn, salon, b, sid, date(2026, 12, 1), _welcome(conn, a)["id"])
    assert _welcome(conn, a)["status"] == "vigente"


def test_servicio_o_cliente_de_otro_salon(conn, salon):
    otro = core.create_salon(conn, "Glam Studio", "829-555-0000")
    cid = _cliente(conn, salon)
    sid_otro = core.add_service(conn, otro, "Cejas", 15)
    with pytest.raises(ValueError):
        core.record_visit(conn, salon, cid, sid_otro, date(2026, 12, 1), None)
    with pytest.raises(ValueError):
        core.record_visit(conn, otro, cid, sid_otro, date(2026, 12, 1), None)


def test_volver_antes_cancela_recordatorio(conn, salon):
    cid = _cliente(conn, salon)
    sid = core.add_service(conn, salon, "Acrílicas", 15)
    v1 = core.record_visit(conn, salon, cid, sid, date(2026, 12, 1), None)
    v2 = core.record_visit(conn, salon, cid, sid, date(2026, 12, 6), None)
    st = lambda v: conn.execute("SELECT status FROM messages WHERE visit_id=?", (v,)).fetchone()[0]
    assert st(v1) == "cancelado" and st(v2) == "pendiente"


# ---------- Task 5: cumpleaños y cola de Hoy ----------

def test_cumple_crea_cupon_y_mensaje(conn, salon):
    cid = _cliente(conn, salon, bday_day=6, bday_month=12)
    assert core.generate_birthdays(conn, salon, date(2026, 12, 6)) == 1
    c = conn.execute("SELECT * FROM coupons WHERE client_id=? AND kind='birthday'", (cid,)).fetchone()
    assert (c["expires"], c["service_name"], c["pct"], c["status"]) == ("2026-12-13", "Lavado", 10, "vigente")
    m = conn.execute("SELECT * FROM messages WHERE client_id=? AND kind='birthday'", (cid,)).fetchone()
    assert m["due"] == "2026-12-06" and m["coupon_id"] == c["id"]


def test_cumple_no_duplica(conn, salon):
    cid = _cliente(conn, salon, bday_day=6, bday_month=12)
    core.today_queue(conn, salon, date(2026, 12, 6))
    core.today_queue(conn, salon, date(2026, 12, 6))
    assert conn.execute("SELECT COUNT(*) FROM coupons WHERE client_id=? AND kind='birthday'", (cid,)).fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM messages WHERE client_id=? AND kind='birthday'", (cid,)).fetchone()[0] == 1


def test_cumple_sin_consentimiento_no_se_genera(conn, salon):
    _cliente(conn, salon, bday_day=6, bday_month=12, consent=False)
    assert core.generate_birthdays(conn, salon, date(2026, 12, 6)) == 0


def test_29_febrero(conn, salon):
    cid = _cliente(conn, salon, bday_day=29, bday_month=2)
    assert core.generate_birthdays(conn, salon, date(2027, 2, 28)) == 1
    assert core.generate_birthdays(conn, salon, date(2028, 2, 28)) == 0
    assert core.generate_birthdays(conn, salon, date(2028, 2, 29)) == 1


def test_cupon_cumple_vencido_no_activo(conn, salon):
    cid = _cliente(conn, salon, bday_day=6, bday_month=12)
    core.generate_birthdays(conn, salon, date(2026, 12, 6))
    kinds = lambda d: [c["kind"] for c in core.active_coupons(conn, salon, cid, on=d)]
    assert "birthday" in kinds(date(2026, 12, 13))
    assert "birthday" not in kinds(date(2026, 12, 14))


def test_cola_incluye_atrasados(conn, salon):
    cid = _cliente(conn, salon)
    sid = core.add_service(conn, salon, "Acrílicas", 15)
    hoy = date(2026, 12, 20)
    core.record_visit(conn, salon, cid, sid, hoy - timedelta(days=16), None)
    q = core.today_queue(conn, salon, hoy)
    assert len(q["reminder"]) == 1 and q["reminder"][0]["overdue"] is True
    assert "Acrílicas" in q["reminder"][0]["text"]


def test_cola_no_incluye_futuros(conn, salon):
    cid = _cliente(conn, salon)
    sid = core.add_service(conn, salon, "Acrílicas", 15)
    core.record_visit(conn, salon, cid, sid, date(2026, 12, 10), None)
    assert core.today_queue(conn, salon, date(2026, 12, 20))["reminder"] == []


def test_cola_texto_y_link(conn, salon):
    cid = _cliente(conn, salon)
    q = core.today_queue(conn, salon, core.today())
    item = q["welcome"][0]
    assert _welcome(conn, cid)["code"] in item["text"]
    assert item["link"].startswith("https://wa.me/1809")
    assert item["client_name"] == "Ana Pérez"


def test_cola_otro_salon_aislada(conn, salon):
    otro = core.create_salon(conn, "Glam Studio", "829-555-0000")
    _cliente(conn, salon)
    assert core.today_queue(conn, otro, core.today())["welcome"] == []


def test_marcar_enviado(conn, salon):
    _cliente(conn, salon)
    hoy = core.today()
    mid = core.today_queue(conn, salon, hoy)["welcome"][0]["id"]
    core.mark_message(conn, salon, mid, "enviado")
    assert core.today_queue(conn, salon, hoy)["welcome"] == []
    assert conn.execute("SELECT sent_at FROM messages WHERE id=?", (mid,)).fetchone()[0]


def test_marcar_mensaje_de_otro_salon(conn, salon):
    otro = core.create_salon(conn, "Glam Studio", "829-555-0000")
    _cliente(conn, salon)
    mid = core.today_queue(conn, salon, core.today())["welcome"][0]["id"]
    with pytest.raises(ValueError):
        core.mark_message(conn, otro, mid, "enviado")
    with pytest.raises(ValueError):
        core.mark_message(conn, salon, mid, "borrado")


# ---------- Revisión final ----------

def test_cumple_atrasado_se_recupera(conn, salon):
    cid = _cliente(conn, salon, bday_day=6, bday_month=12)
    conn.execute("UPDATE clients SET created='2026-01-01T09:00:00-04:00' WHERE id=?", (cid,))
    conn.commit()
    q = core.today_queue(conn, salon, date(2026, 12, 8))  # nadie abrió Hoy el 6 ni el 7
    assert len(q["birthday"]) == 1 and q["birthday"][0]["overdue"] is True
    c = conn.execute("SELECT expires FROM coupons WHERE client_id=? AND kind='birthday'", (cid,)).fetchone()
    assert c["expires"] == "2026-12-13"


def test_cliente_nuevo_no_recibe_cumple_pasado(conn, salon):
    cid = _cliente(conn, salon, bday_day=6, bday_month=12)
    conn.execute("UPDATE clients SET created='2026-12-07T09:00:00-04:00' WHERE id=?", (cid,))
    conn.commit()
    assert core.today_queue(conn, salon, date(2026, 12, 8))["birthday"] == []
