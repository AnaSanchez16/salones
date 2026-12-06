# Tarjeta de sellos Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Cada servicio registrado suma un sello; al llegar a la meta se crea un cupón de premio y un mensaje en «Hoy»; la clienta ve su tarjeta en un enlace secreto `/t/<token>`.

**Architecture:** Lógica en `core.py` (sin Flask), migración idempotente de la base en `db.py`, rutas públicas en `public.py`, pantallas del salón en `salon.py` + plantillas Jinja.

**Tech Stack:** Python 3.11, Flask 3.1, sqlite3, qrcode, pytest.

**Spec:** `docs/superpowers/specs/2026-12-06-tarjeta-sellos-design.md`

## Global Constraints
- Meta por defecto 10 sellos (rango 2–50); premio por defecto 100 % en «Manicura»; validez por defecto 30 días (rango 1–365).
- Nuevo tipo `reward` para `coupons.kind` y `messages.kind`.
- Token de tarjeta: `secrets.token_urlsafe(9)`, único, nunca nulo.
- Toda consulta del salón filtra por `salon_id`. Textos de la interfaz en español.
- La base existente se migra sola al arrancar, sin perder datos, con copia previa `<db>.antes_sellos`.

## Review Focus
- Base de datos vieja (tabla `coupons` con CHECK sin `reward`): debe migrar sin perder filas ni romper claves foráneas.
- Enlace `/t/<token>` inválido o de salón desactivado: 404 amable, nunca datos de otra clienta.
- Clienta que sigue viniendo con el premio sin usar: el contador sigue desde 0, no pasa de la meta.
- Salón que baja la meta por debajo de los sellos actuales: el premio sale en el siguiente servicio.
- Canjear el cupón de premio cuenta como servicio y suma sello (no regala premios en cadena de inmediato).

---

### Task 1: Esquema y migración

**Files:**
- Modify: `salones/schema.sql`, `salones/db.py`, `salones/__init__.py` (`_bootstrap`)
- Test: `tests/test_migracion.py`

**Interfaces:**
- Produces: `db.needs_migration(conn) -> bool`, `db.migrate(conn) -> None` (idempotente; `init_db` la llama al final).
- Columnas nuevas: `salons.stamps_goal INTEGER NOT NULL DEFAULT 10`, `salons.reward_service TEXT NOT NULL DEFAULT 'Manicura'`, `salons.reward_days INTEGER NOT NULL DEFAULT 30`, `salons.tpl_reward TEXT NOT NULL DEFAULT ''`, `clients.stamps INTEGER NOT NULL DEFAULT 0`, `clients.card_token TEXT` + índice único `ux_clients_card`.

- [ ] **Step 1: Tests** `test_bd_vieja_migra_sin_perder_datos` (crea un archivo con el esquema viejo literal —coupons/messages sin `reward`, sin columnas nuevas—, 1 salón, 1 clienta, 1 cupón welcome, 1 mensaje; `create_app` sobre él; asserts: filas conservadas, se puede insertar coupon y message `kind='reward'`, `card_token` no nulo y único, `stamps_goal==10`, `tpl_reward` no vacío, existe `<db>.antes_sellos`, `PRAGMA foreign_key_check` vacío) y `test_migracion_idempotente` (`migrate` dos veces sobre base nueva no falla; `needs_migration` es False).
- [ ] **Step 2:** `python -m pytest tests/test_migracion.py -q` → FAIL.
- [ ] **Step 3:** Implementar. Reconstruir `coupons`/`messages` tomando su `sql` de `sqlite_master`, reemplazando la lista del CHECK para añadir `'reward'`, creando `<tabla>_new`, copiando con `INSERT ... SELECT *`, `DROP`, `RENAME`, con `PRAGMA foreign_keys=OFF` alrededor; luego `ALTER TABLE ADD COLUMN` para las que falten; rellenar `card_token` vacíos; `tpl_reward` vacío → `core.DEFAULT_TPL_REWARD`; `tpl_welcome` igual al texto viejo por defecto → nuevo por defecto. `_bootstrap` copia el archivo a `.antes_sellos` solo si `needs_migration`.
- [ ] **Step 4:** Suite completa → PASS.
- [ ] **Step 5:** Commit `Tarjeta de sellos: esquema y migración`.

### Task 2: Lógica de sellos y premio

**Files:** Modify `salones/core.py`; Test `tests/test_core.py`

**Interfaces:**
- Consumes: columnas de Task 1.
- Produces: `DEFAULT_TPL_REWARD`, nuevo `DEFAULT_TPL_WELCOME` con `{tarjeta}`; `record_visit` suma sello y, al llegar a la meta, crea cupón `reward` (pct 100, `service_name=reward_service`, `expires=visit_date+reward_days`) y mensaje `reward` (due = visit_date) y pone `stamps=0`; `register_client` y la migración ponen `card_token`; `card_info(conn, token) -> dict | None` con `salon`, `client`, `stamps`, `goal`, `reward` (cupón vigente o None); `today_queue(conn, salon_id, on, base_url="")` añade clave `reward` y variable `{tarjeta}` = `base_url + "/t/" + token`.

- [ ] **Step 1: Tests:** `test_cada_servicio_suma_un_sello`, `test_al_llegar_a_la_meta_sale_premio_y_vuelve_a_cero` (meta 3: tras 3 visitas stamps==0, 1 cupón reward 100 % «Manicura» vence +30 días, 1 mensaje reward), `test_canjear_premio_suma_sello_y_no_da_otro`, `test_bajar_meta_da_premio_en_siguiente_servicio`, `test_card_info_token_invalido_es_none`, `test_cola_incluye_premio_con_enlace_tarjeta` (texto contiene `http://x/t/<token>`), `test_bienvenida_incluye_enlace_tarjeta`.
- [ ] **Step 2:** Correr → FAIL.
- [ ] **Step 3:** Implementar.
- [ ] **Step 4:** Suite → PASS.
- [ ] **Step 5:** Commit `Tarjeta de sellos: sellos y premio`.

### Task 3: Pantallas

**Files:** Modify `salones/public.py`, `salones/salon.py`, `templates/hoy.html`, `templates/cliente.html`, `templates/ajustes.html`, `static/style.css`; Create `templates/tarjeta.html`; Test `tests/test_routes.py`

- [ ] **Step 1: Tests:** `test_tarjeta_publica_muestra_sellos` (GET `/t/<token>` 200, contiene nombre del salón y «3 de 10»), `test_tarjeta_token_malo_404`, `test_tarjeta_salon_desactivado_404`, `test_tarjeta_qr_png`, `test_hoy_muestra_premio`, `test_ficha_muestra_sellos_y_enlace`, `test_ajustes_guarda_meta_y_premio` (y rechaza meta 1 y 51).
- [ ] **Step 2:** Correr → FAIL.
- [ ] **Step 3:** Implementar: `/t/<token>` (logo vía `public.logo`, cuadrícula de `goal` círculos con `stamps` llenos, premio, cupón vigente, QR `/t/<token>/qr.png` que codifica la URL de la tarjeta); «Hoy» con sección «Premios 🎁» primero; ficha con «Sellos: n de meta», tipo de cupón «Premio» y botón «Enviar tarjeta por WhatsApp»; Ajustes con sección «Tarjeta de sellos» y `{tarjeta}` en la ayuda.
- [ ] **Step 4:** Suite → PASS.
- [ ] **Step 5:** Commit `Tarjeta de sellos: pantallas`, y actualizar LEEME (reglas de la tarjeta).
