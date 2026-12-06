"""Lógica de negocio de la app de salones. No depende de Flask: recibe una conexión SQLite."""
import random
import re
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

DEFAULT_TPL_WELCOME = (
    "¡Hola {nombre}! Bienvenida a {salon} 💅 Tu cupón de 10% para tu primer servicio es {cupon}. ¡Te esperamos!"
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
        "INSERT INTO salons (name, slug, whatsapp, tpl_welcome, tpl_reminder, tpl_birthday, created) "
        "VALUES (?,?,?,?,?,?,?)",
        (name, slug, normalize_phone(whatsapp), DEFAULT_TPL_WELCOME, DEFAULT_TPL_REMINDER,
         DEFAULT_TPL_BIRTHDAY, now_iso()),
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
            "INSERT INTO clients (salon_id, name, phone, bday_day, bday_month, bday_year, consent, created) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (salon_id, name, phone, bday_day, bday_month, bday_year, 1 if consent else 0, now_iso()),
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
