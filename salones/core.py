"""Lógica de negocio de la app de salones. No depende de Flask: recibe una conexión SQLite."""
import random
import re
import secrets
import sqlite3
import string
import unicodedata
from datetime import date, datetime, timedelta, timezone
from urllib.parse import quote
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

try:
    TZ = ZoneInfo("America/Santo_Domingo")
except ZoneInfoNotFoundError:  # Windows sin tzdata: RD es UTC-4 todo el año (sin horario de verano)
    TZ = timezone(timedelta(hours=-4), "AST")
RD_PREFIJOS = ("809", "829", "849")

OLD_TPL_WELCOME = (
    "¡Hola {nombre}! Bienvenida a {salon} 💅 Tu cupón de 10% para tu primer servicio es {cupon}. ¡Te esperamos!"
)
DEFAULT_TPL_WELCOME = (
    "¡Hola {nombre}! Bienvenida a {salon} 💅 Tu cupón de 10% para tu primer servicio es {cupon}. "
    "Aquí está tu tarjeta de sellos: {tarjeta} ¡Te esperamos!"
)
DEFAULT_TPL_REWARD = (
    "¡Felicidades, {nombre}! 🎁 Completaste tu tarjeta en {salon}: tienes {servicio} GRATIS con el cupón {cupon}, "
    "válido hasta el {vence}. Tu tarjeta: {tarjeta}"
)
DEFAULT_TPL_REMINDER = (
    "¡Hola {nombre}! Ya pasaron unos días desde tu {servicio} en {salon}. ¿Te agendamos tu próxima cita?"
)
DEFAULT_TPL_BIRTHDAY = (
    "¡Feliz cumpleaños, {nombre}! 🎉 En {salon} te regalamos 10% en {servicio} con el cupón {cupon}, "
    "válido hasta el {vence}."
)


# ---------- utilidades ----------

def today() -> date:
    return datetime.now(TZ).date()


def now_iso() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")


def _sin_acentos(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))


def normalize_phone(raw: str) -> str:
    """Devuelve el teléfono en formato E.164. Lanza ValueError si no es válido."""
    if not raw or not raw.strip():
        raise ValueError("Escriba un número de WhatsApp.")
    tenia_mas = raw.strip().startswith("+")
    digitos = re.sub(r"\D", "", raw)
    if len(digitos) == 10 and digitos[:3] in RD_PREFIJOS:
        return "+1" + digitos
    if len(digitos) == 11 and digitos[0] == "1" and digitos[1:4] in RD_PREFIJOS:
        return "+" + digitos
    if tenia_mas and 8 <= len(digitos) <= 15:
        return "+" + digitos
    raise ValueError("El número de WhatsApp no es válido. Ejemplo: 809-555-1234")


def wa_link(phone: str, text: str) -> str:
    return f"https://wa.me/{phone.lstrip('+')}?text={quote(text, safe='')}"


class _Vacio(dict):
    def __missing__(self, key):
        return ""


def render(tpl: str, **vals) -> str:
    """Rellena {variables}; las que falten quedan vacías y las llaves sueltas se dejan tal cual."""
    datos = _Vacio(vals)
    return re.sub(r"\{(\w+)\}", lambda m: str(datos[m.group(1)]), tpl)


def _slugify(texto: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", _sin_acentos(texto).lower()).strip("-")
    return s or "salon"


def new_code(conn: sqlite3.Connection, salon_name: str) -> str:
    letras = re.sub(r"[^A-Z]", "", _sin_acentos(salon_name).upper())
    prefijo = (letras[:5] or "CUPON")
    for _ in range(200):
        code = f"{prefijo}-{random.randint(0, 9999):04d}"
        if not conn.execute("SELECT 1 FROM coupons WHERE code=?", (code,)).fetchone():
            return code
    # Muy improbable: se agotaron combinaciones; se alarga el código.
    return f"{prefijo}-{''.join(random.choices(string.digits, k=8))}"


def _salon(conn, salon_id):
    s = conn.execute("SELECT * FROM salons WHERE id=?", (salon_id,)).fetchone()
    if not s:
        raise ValueError("Salón no encontrado.")
    return s


def _valida_cumple(day, month, year):
    if day is None and month is None:
        return
    if not day or not month:
        raise ValueError("Indique el día y el mes del cumpleaños.")
    try:
        date(year or 2000, int(month), int(day))  # 2000 es bisiesto: acepta el 29/02
    except (ValueError, TypeError):
        raise ValueError("La fecha de cumpleaños no es válida.")


# ---------- salones y clientes ----------

def create_salon(conn: sqlite3.Connection, name: str, whatsapp: str) -> int:
    name = (name or "").strip()
    if not name:
        raise ValueError("Escriba el nombre del salón.")
    base = _slugify(name)
    slug, n = base, 2
    while conn.execute("SELECT 1 FROM salons WHERE slug=?", (slug,)).fetchone():
        slug, n = f"{base}-{n}", n + 1
    cur = conn.execute(
        "INSERT INTO salons (name, slug, whatsapp, tpl_welcome, tpl_reminder, tpl_birthday, tpl_reward, created) "
        "VALUES (?,?,?,?,?,?,?,?)",
        (name, slug, normalize_phone(whatsapp), DEFAULT_TPL_WELCOME, DEFAULT_TPL_REMINDER,
         DEFAULT_TPL_BIRTHDAY, DEFAULT_TPL_REWARD, now_iso()),
    )
    salon_id = cur.lastrowid
    conn.execute("INSERT INTO services (salon_id, name, reminder_days) VALUES (?, 'Lavado', 15)", (salon_id,))
    conn.commit()
    return salon_id


def register_client(conn: sqlite3.Connection, salon_id: int, name: str, phone: str,
                    bday_day: int | None, bday_month: int | None, bday_year: int | None,
                    consent: bool) -> tuple[int, bool]:
    """Registra un cliente. Devuelve (client_id, es_nuevo). Solo los nuevos reciben cupón de bienvenida."""
    name = (name or "").strip()
    if not name:
        raise ValueError("Escriba el nombre.")
    phone = normalize_phone(phone)
    _valida_cumple(bday_day, bday_month, bday_year)
    salon = _salon(conn, salon_id)

    existe = conn.execute("SELECT id FROM clients WHERE salon_id=? AND phone=?", (salon_id, phone)).fetchone()
    if existe:
        return existe["id"], False

    hoy = today()
    with conn:
        cid = conn.execute(
            "INSERT INTO clients (salon_id, name, phone, bday_day, bday_month, bday_year, consent, created, card_token) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (salon_id, name, phone, bday_day, bday_month, bday_year, 1 if consent else 0, now_iso(),
             secrets.token_urlsafe(9)),
        ).lastrowid
        cup = conn.execute(
            "INSERT INTO coupons (salon_id, client_id, kind, code, pct, issued) VALUES (?,?,'welcome',?,?,?)",
            (salon_id, cid, new_code(conn, salon["name"]), salon["welcome_pct"], hoy.isoformat()),
        ).lastrowid
        conn.execute(
            "INSERT INTO messages (salon_id, client_id, kind, due, coupon_id) VALUES (?,?,'welcome',?,?)",
            (salon_id, cid, hoy.isoformat(), cup),
        )
    return cid, True


# ---------- servicios, canje y recordatorios ----------

def add_service(conn: sqlite3.Connection, salon_id: int, name: str, reminder_days: int = 15) -> int:
    name = (name or "").strip()
    if not name:
        raise ValueError("Escriba el nombre del servicio.")
    reminder_days = int(reminder_days)
    if not 1 <= reminder_days <= 365:
        raise ValueError("Los días para el recordatorio deben estar entre 1 y 365.")
    _salon(conn, salon_id)
    cur = conn.execute("INSERT INTO services (salon_id, name, reminder_days) VALUES (?,?,?)",
                       (salon_id, name, reminder_days))
    conn.commit()
    return cur.lastrowid


def active_coupons(conn: sqlite3.Connection, salon_id: int, client_id: int, on: date | None = None) -> list:
    on = on or today()
    return conn.execute(
        "SELECT * FROM coupons WHERE salon_id=? AND client_id=? AND status='vigente' "
        "AND (expires IS NULL OR expires >= ?) ORDER BY id",
        (salon_id, client_id, on.isoformat()),
    ).fetchall()


def record_visit(conn: sqlite3.Connection, salon_id: int, client_id: int, service_id: int,
                 visit_date: date, coupon_id: int | None) -> int:
    """Registra un servicio, canjea el cupón indicado, vence la bienvenida y programa el recordatorio."""
    cli = conn.execute("SELECT * FROM clients WHERE id=? AND salon_id=?", (client_id, salon_id)).fetchone()
    if not cli:
        raise ValueError("Cliente no encontrado.")
    salon = _salon(conn, salon_id)
    serv = conn.execute("SELECT * FROM services WHERE id=? AND salon_id=?", (service_id, salon_id)).fetchone()
    if not serv:
        raise ValueError("Servicio no encontrado.")
    if coupon_id:
        vigentes = {c["id"] for c in active_coupons(conn, salon_id, client_id, on=visit_date)}
        if int(coupon_id) not in vigentes:
            raise ValueError("Ese cupón no es válido para este cliente (ya se usó, venció o es de otra persona).")

    with conn:
        vid = conn.execute(
            "INSERT INTO visits (salon_id, client_id, service_id, date, coupon_id) VALUES (?,?,?,?,?)",
            (salon_id, client_id, service_id, visit_date.isoformat(), coupon_id or None),
        ).lastrowid
        if coupon_id:
            conn.execute("UPDATE coupons SET status='canjeado', visit_id=? WHERE id=?", (vid, coupon_id))
        # La bienvenida vale solo para el primer servicio: si no se usó, vence ahora.
        conn.execute("UPDATE coupons SET status='vencido' WHERE client_id=? AND kind='welcome' AND status='vigente'",
                     (client_id,))
        # Si volvió antes de tiempo, el recordatorio pendiente de ese servicio ya no hace falta.
        conn.execute(
            "UPDATE messages SET status='cancelado' WHERE client_id=? AND kind='reminder' "
            "AND service_id=? AND status='pendiente'",
            (client_id, service_id),
        )
        due = visit_date + timedelta(days=serv["reminder_days"])
        conn.execute(
            "INSERT INTO messages (salon_id, client_id, kind, due, service_id, visit_id) "
            "VALUES (?,?,'reminder',?,?,?)",
            (salon_id, client_id, due.isoformat(), service_id, vid),
        )
        # Tarjeta de sellos: 1 sello por servicio; al llegar a la meta, premio y la tarjeta vuelve a cero.
        sellos = cli["stamps"] + 1
        if sellos >= salon["stamps_goal"]:
            premio = conn.execute(
                "INSERT INTO coupons (salon_id, client_id, kind, code, pct, service_name, issued, expires) "
                "VALUES (?,?,'reward',?,100,?,?,?)",
                (salon_id, client_id, new_code(conn, salon["name"]), salon["reward_service"], visit_date.isoformat(),
                 (visit_date + timedelta(days=salon["reward_days"])).isoformat()),
            ).lastrowid
            conn.execute(
                "INSERT INTO messages (salon_id, client_id, kind, due, coupon_id, visit_id) VALUES (?,?,'reward',?,?,?)",
                (salon_id, client_id, visit_date.isoformat(), premio, vid),
            )
            sellos = 0
        conn.execute("UPDATE clients SET stamps=? WHERE id=?", (sellos, client_id))
    return vid


def card_info(conn: sqlite3.Connection, token: str) -> dict | None:
    """Datos de la tarjeta de sellos para el enlace público. None si el enlace no existe."""
    if not token:
        return None
    cli = conn.execute("SELECT * FROM clients WHERE card_token=?", (token,)).fetchone()
    if not cli:
        return None
    salon = _salon(conn, cli["salon_id"])
    premio = conn.execute(
        "SELECT * FROM coupons WHERE client_id=? AND kind='reward' AND status='vigente' AND expires >= ? "
        "ORDER BY id DESC LIMIT 1",
        (cli["id"], today().isoformat()),
    ).fetchone()
    return {"salon": salon, "client": cli, "stamps": cli["stamps"], "goal": salon["stamps_goal"], "reward": premio}


# ---------- cumpleaños y cola de Hoy ----------

def _es_bisiesto(y: int) -> bool:
    return y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)


def generate_birthdays(conn: sqlite3.Connection, salon_id: int, on: date) -> int:
    """Crea el cupón y el mensaje de cumpleaños de quienes cumplen `on`. No duplica. Devuelve cuántos creó."""
    salon = _salon(conn, salon_id)
    dias = [(on.day, on.month)]
    if on.month == 2 and on.day == 28 and not _es_bisiesto(on.year):
        dias.append((29, 2))  # los del 29 de febrero celebran el 28 en años no bisiestos
    creados = 0
    for d, m in dias:
        clientes = conn.execute(
            "SELECT c.id FROM clients c WHERE c.salon_id=? AND c.consent=1 AND c.bday_day=? AND c.bday_month=? "
            "AND substr(c.created, 1, 10) <= ? "
            "AND NOT EXISTS (SELECT 1 FROM messages x WHERE x.client_id=c.id AND x.kind='birthday' AND x.due=?)",
            (salon_id, d, m, on.isoformat(), on.isoformat()),
        ).fetchall()
        for c in clientes:
            with conn:
                cup = conn.execute(
                    "INSERT INTO coupons (salon_id, client_id, kind, code, pct, service_name, issued, expires) "
                    "VALUES (?,?,'birthday',?,?,?,?,?)",
                    (salon_id, c["id"], new_code(conn, salon["name"]), salon["birthday_pct"],
                     salon["birthday_service"], on.isoformat(),
                     (on + timedelta(days=salon["birthday_days"])).isoformat()),
                ).lastrowid
                conn.execute(
                    "INSERT INTO messages (salon_id, client_id, kind, due, coupon_id) VALUES (?,?,'birthday',?,?)",
                    (salon_id, c["id"], on.isoformat(), cup),
                )
            creados += 1
    return creados


def _fecha_corta(iso: str | None) -> str:
    if not iso:
        return ""
    d = date.fromisoformat(iso)
    meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
             "septiembre", "octubre", "noviembre", "diciembre"]
    return f"{d.day} de {meses[d.month - 1]}"


def today_queue(conn: sqlite3.Connection, salon_id: int, on: date, base_url: str = "") -> dict[str, list[dict]]:
    """Mensajes por enviar hoy (y atrasados), agrupados por tipo, con el texto y el enlace de WhatsApp."""
    salon = _salon(conn, salon_id)
    # Recupera los cumpleaños de los días en que nadie abrió «Hoy» (p. ej. el salón cerró),
    # mientras su cupón todavía estaría vigente.
    for atras in range(salon["birthday_days"], -1, -1):
        generate_birthdays(conn, salon_id, on - timedelta(days=atras))
    # Un cupón que ya se usó o venció no se anuncia: su mensaje se cancela.
    conn.execute(
        "UPDATE messages SET status='cancelado' WHERE salon_id=? AND status='pendiente' AND coupon_id IS NOT NULL "
        "AND coupon_id IN (SELECT id FROM coupons WHERE status!='vigente' OR (expires IS NOT NULL AND expires < ?))",
        (salon_id, on.isoformat()),
    )
    conn.commit()
    filas = conn.execute(
        "SELECT m.*, c.name AS client_name, c.phone, c.card_token, s.name AS service_name, k.code, k.expires, "
        "k.service_name AS coupon_service "
        "FROM messages m JOIN clients c ON c.id=m.client_id "
        "LEFT JOIN services s ON s.id=m.service_id LEFT JOIN coupons k ON k.id=m.coupon_id "
        "WHERE m.salon_id=? AND m.status='pendiente' AND m.due<=? AND c.consent=1 "
        "ORDER BY m.due, m.id",
        (salon_id, on.isoformat()),
    ).fetchall()
    tpl = {"welcome": salon["tpl_welcome"], "reminder": salon["tpl_reminder"], "birthday": salon["tpl_birthday"],
           "reward": salon["tpl_reward"] or DEFAULT_TPL_REWARD}
    cola = {"welcome": [], "reminder": [], "birthday": [], "reward": []}
    for f in filas:
        texto = render(
            tpl[f["kind"]], nombre=f["client_name"].split()[0], salon=salon["name"], cupon=f["code"] or "",
            servicio=f["coupon_service"] if f["kind"] in ("birthday", "reward") else (f["service_name"] or ""),
            vence=_fecha_corta(f["expires"]), tarjeta=f"{base_url}/t/{f['card_token']}",
        )
        cola[f["kind"]].append({
            "id": f["id"], "client_id": f["client_id"], "client_name": f["client_name"], "phone": f["phone"],
            "due": f["due"], "overdue": f["due"] < on.isoformat(), "text": texto, "link": wa_link(f["phone"], texto),
        })
    return cola


def mark_message(conn: sqlite3.Connection, salon_id: int, message_id: int, status: str) -> None:
    if status not in ("enviado", "omitido"):
        raise ValueError("Estado no válido.")
    cur = conn.execute(
        "UPDATE messages SET status=?, sent_at=? WHERE id=? AND salon_id=? AND status='pendiente'",
        (status, now_iso(), message_id, salon_id),
    )
    if cur.rowcount == 0:
        conn.rollback()
        raise ValueError("Mensaje no encontrado.")
    conn.commit()
