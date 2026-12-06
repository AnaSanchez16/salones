# Tarjeta de sellos — diseño corto

**Para qué:** que la clienta vuelva al mismo salón. Cada servicio le da un sello y, al completar la tarjeta,
gana un servicio gratis. La ve en su celular con un enlace. También sirve como argumento de venta de la app
(después se hará un video anunciándola).

## Aprobado por Ana
- 1 sello por cada servicio registrado, automático. Cuenta aunque ese día haya usado un cupón.
- Meta por defecto: **10 sellos**, configurable por salón en Ajustes.
- Premio: cupón **100 % en «Manicura»** (servicio configurable), válido **30 días** (configurable).
- La clienta ve su tarjeta con un **enlace secreto** `/t/<token>`, sin usuario ni clave: logo, nombre del
  salón, sus sellos (p. ej. 7/10), el premio, el cupón de premio si lo tiene y un QR.
- El enlace se envía por WhatsApp con un toque: en la **bienvenida** y en un mensaje nuevo
  **«¡Ganaste tu premio!»** en la pantalla Hoy. En la ficha de la clienta se ven sus sellos y hay un botón para
  enviarle el enlace.
- **No ahora:** Apple Wallet ni Google Wallet; sellos manuales sin servicio.

## Enfoques considerados
- **A. Enlace web por WhatsApp (elegido):** gratis, funciona en cualquier celular, se hace con lo que ya hay.
- **B. Apple/Google Wallet:** más vistoso, pero cuesta 99 US$/año (Apple), exige registro con Google y mucho
  más trabajo. Descartado por ahora.

## Decisiones mías (corregibles)
- **El conteo vuelve a cero al ganar el premio**, no al canjearlo: así nunca se pasa de 10/10 si la clienta
  sigue viniendo antes de usar el premio. Mientras el premio esté vigente, la tarjeta lo muestra arriba.
- El contador vive en `clients.stamps`. Si el salón baja la meta, el premio sale en el siguiente servicio.
- Variable nueva `{tarjeta}` (enlace) en todos los textos. Los salones que conservan el texto de bienvenida
  original pasan al nuevo, que incluye el enlace; los que lo cambiaron no se tocan.
- La base de datos existente se actualiza sola al arrancar (columnas nuevas y el tipo de cupón/mensaje
  «reward»), con una copia previa `salones.db.antes_sellos`.
- El QR de la tarjeta lleva a la propia tarjeta (para compartirla o abrirla en otro celular).
