# App para salones de belleza y nails bars

Los clientes se registran escaneando un código QR y reciben un **cupón de 10 %** para su primer servicio.
Después de cada servicio, a los 15 o 20 días (según el servicio), el salón les envía un **recordatorio** para volver,
y el día de su **cumpleaños** reciben **10 % en lavado** (el salón puede cambiar el servicio).
Los mensajes salen del WhatsApp del propio salón con **un solo toque**, sin costo.

## Probarla en su computadora

1. Instale **Python 3.10 o superior** desde https://www.python.org (en Windows marque *"Add Python to PATH"*).
2. Haga doble clic en `iniciar_windows.bat` (la primera vez instala lo necesario).
3. Abra **http://localhost:5000** — usuario `admin`, clave `cambiame123`. Se le pedirá cambiarla.

## Cómo se usa

**Usted (administradora):** en *Salones* cree cada salón con su nombre, su WhatsApp y el usuario del dueño.
El dueño entra con la clave `cambiame123` y se le pide cambiarla. Si un salón no paga, toque **Desactivar**:
sus usuarios no podrán entrar y su QR mostrará «no disponible». Sus datos se conservan.

**Dueño del salón:**
- *Ajustes:* nombre, WhatsApp, logo, servicio y días del cupón de cumpleaños, y los textos de los mensajes.
- *Ajustes › Servicios:* cada servicio con sus días para el recordatorio (por ejemplo, uñas 15, tinte 20).
- *Ajustes › Usuarios:* crear recepcionistas.

**Recepción:**
- *QR:* imprimirlo y ponerlo en el mostrador, o compartir el enlace en Instagram.
- *Hoy:* la lista de mensajes del día (bienvenidas, recordatorios y cumpleaños, incluidos los atrasados).
  Toque **Enviar por WhatsApp**: se abre WhatsApp con el texto listo; solo hay que darle a enviar.
- *Clientes › ficha:* **Registrar servicio**, elegir el cupón si lo usa y guardar. El recordatorio queda programado solo.

### Reglas de los cupones
- **Bienvenida (10 %):** solo para el primer servicio. Si no se usa en esa primera visita, vence.
- **Cumpleaños (10 % en el servicio configurado):** se genera ese día y vale 7 días (configurable).
  Quien nació el 29 de febrero lo recibe el 28 en los años no bisiestos.
- Cada cupón sirve una sola vez.
- Si un cliente vuelve antes de su recordatorio, ese recordatorio se cancela.

### Tarjeta de sellos
- Cada servicio registrado suma **1 sello**, de forma automática (aunque ese día use un cupón).
- Al llegar a la meta (**10** por defecto) se crea un cupón de **premio** (por defecto *Manicura gratis*, válido
  30 días) y aparece en *Hoy › Premios* para enviarlo por WhatsApp. La tarjeta vuelve a empezar en cero.
- Cada clienta tiene su enlace secreto (`/t/...`) donde ve sus sellos, su premio y un QR. Se le envía en la
  bienvenida (variable `{tarjeta}`) y desde su ficha con **Enviar tarjeta por WhatsApp**.
- Meta, servicio gratis, días de validez y texto del mensaje se cambian en *Ajustes*.

## Publicarla en internet

Hace falta un servidor (VPS) con Python, por ejemplo de 5–7 US$/mes, y un dominio con HTTPS.

```bash
pip install -r requirements.txt gunicorn
BEHIND_PROXY=1 gunicorn -w 2 -b 127.0.0.1:8000 "salones:create_app()"
```

`BEHIND_PROXY=1` hace que el QR y los enlaces usen `https://` con su dominio.

Ponga delante un servidor web con HTTPS (Caddy o Nginx con Let's Encrypt). Los datos se guardan en la carpeta
`instance/` (base de datos, logos y la clave secreta de sesiones).

## Respaldos

Copie a diario el archivo `instance/salones.db` a otro lugar (otro disco o la nube). **No suba la carpeta
`instance/` a GitHub**: contiene datos de clientes y la clave secreta.

## Pruebas automáticas

```bash
python -m pytest tests -q
```
