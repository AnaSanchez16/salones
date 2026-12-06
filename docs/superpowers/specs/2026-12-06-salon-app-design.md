# App para salones de belleza y nails bars — Diseño

Fecha: 2026-12-06 · Estado: borrador para aprobación

## 1. Para qué es

Una app web que Ana vende a varios salones de belleza y nails bars (República Dominicana). Su objetivo es que **los clientes vuelvan**:

- Al registrarse, el cliente recibe un **cupón de bienvenida del 10 %**.
- Después de cada servicio, pasados **15 o 20 días** (según el servicio), el salón le envía un **recordatorio** para volver.
- El día de su **cumpleaños**, recibe un mensaje con **10 % de descuento en lavado**.

**Éxito:** un salón puede empezar a usarla el mismo día sin ayuda técnica, y los recordatorios del día se envían en un par de minutos.

## 2. Objetivos, no-objetivos y anti-objetivos

**Objetivos**
- Varios salones en una misma app, cada uno con sus datos totalmente separados.
- Registro del cliente por QR/enlace (lo hace el propio cliente) o por la recepcionista.
- Cupones con código único, de un solo uso, que se pueden marcar como canjeados.
- Pantalla «Hoy» con los mensajes pendientes (bienvenida, recordatorios, cumpleaños), cada uno con su botón de WhatsApp.
- Panel de Ana (super-administradora) para crear, activar y desactivar salones.
- Pensada para usarse desde el celular.

**No-objetivos (por ahora)**
- Envío 100 % automático por la API de WhatsApp Business (queda como futuro plan «Premium»).
- Agenda de citas, cobros, facturación o inventario.
- Cobro automático de la suscripción a los salones (Ana cobra por fuera y activa/desactiva).
- App nativa de Android/iOS.

**Anti-objetivos (sería un fracaso aunque funcione)**
- Que un salón pueda ver clientes de otro salón.
- Que un mismo cupón se pueda usar dos veces.
- Que la recepcionista tenga que escribir los mensajes a mano.
- Que se envíe el mismo recordatorio dos veces o se pierdan recordatorios de días anteriores sin aviso.

## 3. Restricciones

- Tiene que estar **en internet** (los clientes se registran desde su propio celular), no en la PC del salón.
- Los mensajes salen del **WhatsApp del propio salón**, vía enlaces `https://wa.me/<número>?text=<mensaje>`. Gratis y sin aprobación de Meta.
- Los números se guardan en formato internacional (RD: `+1` con prefijo 809/829/849).
- Idioma: español. Zona horaria: `America/Santo_Domingo`.
- Costo de servidor bajo (≈ 5–7 US$/mes).

## 4. Enfoques considerados

| Enfoque | A favor | En contra |
|---|---|---|
| **Python + Flask + base de datos, publicada en un servidor en la nube** (elegido) | Igual que las apps de facturación y lotería de Ana: la puede entender y mantener. Barato y sin dependencia de un proveedor. | Hay que configurar el servidor y los respaldos. |
| Plataforma ya hecha (Firebase u otra) | Arranca rápido, sin servidor propio. | Ata a un proveedor, cuesta más al crecer y no se parece a lo que Ana ya conoce. |

Envío de mensajes: se eligió **WhatsApp de un toque** (gratis, desde el número del salón) frente a la API oficial de WhatsApp (automática, pero de pago y con alta en Meta para cada salón) y a correo/SMS (poco leído o de pago).

## 5. Cómo funciona (decidido)

### Roles
- **Ana (super-admin):** crea salones, los activa o desactiva y ve un resumen (nº de clientes y servicios por salón).
- **Dueño del salón (admin):** configura su salón (nombre, logo, número de WhatsApp, textos de los mensajes), sus servicios y sus usuarios.
- **Recepcionista:** registra clientes y servicios, canjea cupones y envía los mensajes del día.
- **Cliente:** no tiene cuenta; solo llena el formulario de registro del QR.

Un salón desactivado no puede entrar y su formulario de registro muestra «no disponible».

### Registro del cliente
- Cada salón tiene un enlace propio (`/r/<código-del-salón>`) y un QR imprimible.
- Formulario: nombre, WhatsApp, fecha de cumpleaños (día y mes; el año es opcional) y aceptación de recibir mensajes.
- Si el número ya está registrado en ese salón, no se duplica ni se da un segundo cupón.
- Al registrarse se crea el **cupón de bienvenida** y queda un mensaje pendiente en «Hoy».

### Cupones
- Código único y legible (p. ej. `BELLA-4821`), de un solo uso.
- **Bienvenida:** 10 % en el primer servicio. **Vence con el primer servicio:** al registrar el primer servicio del cliente, si se usa se marca «canjeado» y si no se usa se marca «vencido». No se puede aplicar después.
- **Cumpleaños:** 10 % en lavado. Se genera el día del cumpleaños. Válido durante 7 días (decisión del diseño; el salón puede cambiar el número de días). El servicio del regalo («Lavado») también se puede cambiar por salón, porque un nails bar puede no ofrecer lavado (decisión del diseño).
- Al registrar un servicio, la recepcionista ve los cupones vigentes del cliente y marca cuál se usa.

### Servicios y recordatorios
- Cada salón tiene su catálogo de servicios, cada uno con sus **días para el recordatorio** (por defecto 15; editable, p. ej. tinte 20).
- Al registrar un servicio (cliente + servicio + fecha) se programa un recordatorio para `fecha + días`.
- Si el cliente vuelve antes de esa fecha, el recordatorio pendiente de ese mismo tipo de servicio se cancela (ya volvió).

### Pantalla «Hoy»
- Lista los mensajes pendientes de hoy **y los atrasados** (de días anteriores sin enviar), agrupados en Bienvenida, Recordatorios y Cumpleaños.
- Cada fila tiene el nombre, el motivo y un botón **Enviar por WhatsApp** que abre WhatsApp con el texto ya escrito y lo marca como enviado. También tiene «Omitir».
- Los cupones de cumpleaños del día se generan al abrir «Hoy» (y con una tarea diaria si el servidor lo permite), sin duplicarlos.

### Mensajes
- Plantillas editables por salón, con variables `{nombre}`, `{salon}`, `{cupon}`, `{servicio}`, `{vence}`.
- Textos por defecto, cortos y amables, en español dominicano neutro.

## 6. Lo que queda a criterio del constructor
- Base de datos (SQLite para empezar o PostgreSQL), estructura de tablas y proveedor del servidor.
- Diseño visual (limpio, colores suaves, adaptable al logo del salón).
- Cómo se generan los QR (librería de Python) y la seguridad (contraseñas cifradas, sesiones, bloqueo por intentos fallidos, igual que en facturación).
- Respaldo diario de la base de datos.
