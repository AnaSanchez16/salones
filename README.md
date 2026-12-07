# 💅 Salones · Beauty Salon Loyalty App

**[Español](#español) · [English](#english)**

<p>
  <img src="docs/img/hoy.png" alt="Pantalla Hoy" width="66%">
  <img src="docs/img/tarjeta.png" alt="Tarjeta de sellos" width="28%">
</p>

---

## Español

App web **multi-salón** para salones de belleza y nail bars. Las clientas se registran escaneando un
**código QR** y reciben un cupón de bienvenida. Después la app le recuerda al salón **a quién escribirle cada
día**: recordatorios para volver, cumpleaños y premios. Cada mensaje sale del WhatsApp del propio salón con un
solo toque, sin costo de mensajería.

**Por qué la hice:** los salones pequeños pierden clientas porque nadie les escribe para que vuelvan. Las apps
de fidelización cuestan mensualidades altas o necesitan la API de WhatsApp Business. Esta usa enlaces
`wa.me`, así que no tiene costo por mensaje.

### Funciones
- **Registro por QR** (sin app que instalar) con cupón de bienvenida del 10 %.
- **Cola diaria "Hoy":**
  - bienvenidas;
  - recordatorios a los 15 o 20 días según el servicio;
  - cumpleaños;
  - premios.
  - Incluye los atrasados.
- **Tarjeta de sellos digital:** cada servicio suma un sello. Al llegar a la meta se crea un cupón de premio.
  La clienta ve su tarjeta en un enlace secreto con su QR.
- **Multi-salón con roles:** superadmin (yo), dueña del salón y recepción. Un salón que no paga se puede
  desactivar sin perder sus datos.
- **Seguridad:**
  - contraseñas con hash;
  - cambio obligatorio de la clave inicial;
  - bloqueo tras 5 intentos fallidos;
  - protección CSRF;
  - clave de sesión única por instalación.
- **Migraciones de base de datos** que hacen una copia de respaldo antes de cambiar el esquema.

### Tecnologías
| Parte | Tecnología |
|---|---|
| Servidor | Python 3.11 · Flask 3 (blueprints) · SQLite |
| Interfaz | HTML con plantillas Jinja · CSS propio · pensada para celular |
| Extras | `qrcode` + Pillow para los QR · Pillow + ffmpeg para el video promocional |
| Calidad | pytest (83 pruebas: lógica, rutas, permisos y migración) |

### Cómo correrla
```bash
pip install -r requirements.txt
python run.py            # http://localhost:5000  · usuario admin / clave cambiame123
python -m pytest -q
```
El manual de uso para los salones está en [LEEME.md](LEEME.md).

| Registro por QR | Clientes |
|---|---|
| <img src="docs/img/registro.png" width="260"> | <img src="docs/img/clientes.png" width="520"> |

---

## English

A **multi-tenant** web app for beauty salons and nail bars. Clients sign up by scanning a **QR code** and
get a welcome coupon. The app then tells the salon **who to message each day**: come-back reminders,
birthdays and rewards. Each message goes out from the salon's own WhatsApp in one tap, with no messaging cost.

**Why I built it:** small salons lose clients because nobody reaches out to bring them back. Loyalty apps
charge high monthly fees or need the WhatsApp Business API. This one uses `wa.me` links, so there is no
per-message cost.

### Features
- **QR sign-up** (nothing to install) with a 10 % welcome coupon.
- **Daily "Today" queue:**
  - welcomes;
  - reminders after 15 or 20 days depending on the service;
  - birthdays;
  - rewards.
  - Overdue items are included.
- **Digital stamp card:** every service adds a stamp. Reaching the goal creates a reward coupon. The client
  sees her card through a secret link with its own QR code.
- **Multi-tenant with roles:** super-admin, salon owner and front desk. A salon that stops paying can be
  deactivated without losing its data.
- **Security:**
  - hashed passwords;
  - forced change of the initial password;
  - lockout after 5 failed attempts;
  - CSRF protection;
  - a per-install session secret.
- **Database migrations** that back up the database before changing the schema.

### Tech stack
| Part | Technology |
|---|---|
| Server | Python 3.11 · Flask 3 (blueprints) · SQLite |
| UI | Jinja templates · hand-written CSS · mobile-first |
| Extras | `qrcode` + Pillow for QR codes · Pillow + ffmpeg for the promo video |
| Quality | pytest (83 tests: logic, routes, permissions and migration) |

### Running it
```bash
pip install -r requirements.txt
python run.py            # http://localhost:5000  · user admin / password cambiame123
python -m pytest -q
```
