"""Genera el video anuncio vertical (9:16) de la app de salones.

Uso:  python marketing/anuncio.py
Sale: marketing/anuncio_tarjeta.mp4  (720x1280, 30 fps, sin música: añádela en TikTok/Instagram)

Cambie aquí el nombre del salón de ejemplo. El WhatsApp de la llamada final se toma de la
variable de entorno ANUNCIO_WHATSAPP (así el número no queda guardado en el código):
    $env:ANUNCIO_WHATSAPP = "809-555-1234"; python marketing/anuncio.py
"""
import math
import os
import random
import subprocess

from PIL import Image, ImageDraw, ImageFont

SALON = "Ana Nails"
WHATSAPP = os.environ.get("ANUNCIO_WHATSAPP", "")  # vacío = «Escríbeme por WhatsApp»
SALIDA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "anuncio_tarjeta.mp4")

W, H, FPS, DURACION = 720, 1280, 30, 24.0
ROSA, ROSA_OSC, ROSA_CLARO = (217, 70, 122), (120, 24, 70), (253, 232, 239)
BLANCO, TEXTO, VERDE = (255, 255, 255), (43, 36, 48), (37, 211, 102)
F = r"C:\Windows\Fonts"


def fuente(nombre, tam):
    return ImageFont.truetype(os.path.join(F, nombre), tam)


NEGRA = lambda t: fuente("seguibl.ttf", t)   # noqa: E731
BOLD = lambda t: fuente("segoeuib.ttf", t)   # noqa: E731
NORMAL = lambda t: fuente("segoeui.ttf", t)  # noqa: E731


# ---------- utilidades ----------

def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def prog(t, ini, dur):
    return clamp((t - ini) / dur)


def ease_out(p):
    return 1 - (1 - p) ** 3


def rebote(p):
    """Crece un poco más de la cuenta y vuelve: efecto «pop»."""
    if p <= 0:
        return 0.0
    if p >= 1:
        return 1.0
    return 1 + 2.7 * (p - 1) ** 3 + 1.7 * (p - 1) ** 2


def degradado(c1, c2):
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        k = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(c1[i] + (c2[i] - c1[i]) * k) for i in range(3)))
    return img


FONDO_OSC = degradado((150, 30, 90), (60, 10, 45))
FONDO_CLARO = degradado((255, 240, 245), (250, 205, 222))


def capa():
    return Image.new("RGBA", (W, H), (0, 0, 0, 0))


def texto_centrado(d, y, txt, fnt, color, alpha=255, ancho=W - 80):
    """Escribe centrado, partiendo en líneas si no cabe. Devuelve la y final."""
    palabras, lineas, actual = txt.split(), [], ""
    for p in palabras:
        prueba = (actual + " " + p).strip()
        if d.textlength(prueba, font=fnt) <= ancho:
            actual = prueba
        else:
            lineas.append(actual)
            actual = p
    lineas.append(actual)
    alto = fnt.size * 1.15
    for i, ln in enumerate(lineas):
        x = (W - d.textlength(ln, font=fnt)) / 2
        d.text((x, y + i * alto), ln, font=fnt, fill=color + (alpha,))
    return y + len(lineas) * alto


def titulo(base, t, ini, txt, y, fnt, color=BLANCO):
    """Título que sube y aparece."""
    p = ease_out(prog(t, ini, 0.45))
    if p <= 0:
        return
    c = capa()
    texto_centrado(ImageDraw.Draw(c), y + (1 - p) * 40, txt, fnt, color, int(255 * p))
    base.alpha_composite(c)


def check(d, cx, cy, r, color):
    d.line([(cx - r * .45, cy), (cx - r * .1, cy + r * .38), (cx + r * .5, cy - r * .4)], fill=color,
           width=max(3, int(r * .22)), joint="curve")


def regalo(d, cx, cy, r, color):
    d.rectangle([cx - r * .5, cy - r * .2, cx + r * .5, cy + r * .5], fill=color)
    d.rectangle([cx - r * .6, cy - r * .4, cx + r * .6, cy - r * .15], fill=color)
    d.rectangle([cx - r * .08, cy - r * .4, cx + r * .08, cy + r * .5], fill=BLANCO)
    d.ellipse([cx - r * .45, cy - r * .7, cx - r * .02, cy - r * .38], outline=color, width=4)
    d.ellipse([cx + r * .02, cy - r * .7, cx + r * .45, cy - r * .38], outline=color, width=4)


# ---------- piezas ----------

def tarjeta(base, t, y0, sellos_t, aparece):
    """Tarjeta de sellos. sellos_t = lista de instantes en que cae cada sello."""
    p = ease_out(prog(t, aparece, 0.5))
    if p <= 0:
        return
    c = capa()
    d = ImageDraw.Draw(c)
    x0, ancho, alto = 60, W - 120, 470
    y = y0 + (1 - p) * 120
    a = int(255 * p)
    d.rounded_rectangle([x0 + 6, y + 10, x0 + ancho + 6, y + alto + 10], 36, fill=(120, 24, 70, int(50 * p)))
    d.rounded_rectangle([x0, y, x0 + ancho, y + alto], 36, fill=BLANCO + (a,))
    d.text((x0 + 40, y + 34), SALON, font=NEGRA(40), fill=TEXTO + (a,))
    d.text((x0 + 40, y + 88), "Tarjeta de Marta", font=NORMAL(26), fill=(122, 111, 128, a))
    puestos = sum(1 for s in sellos_t if t >= s)
    etq = f"{puestos} de 10"
    tw = d.textlength(etq, font=BOLD(28))
    d.rounded_rectangle([x0 + ancho - tw - 72, y + 40, x0 + ancho - 36, y + 86], 23, fill=ROSA_CLARO + (a,))
    d.text((x0 + ancho - tw - 54, y + 44), etq, font=BOLD(28), fill=ROSA + (a,))
    r = 46
    for i in range(10):
        cx = x0 + 40 + r + (i % 5) * ((ancho - 80 - 2 * r) / 4)
        cy = y + 200 + (i // 5) * 130
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=ROSA + (a,), width=4)
        if i < len(sellos_t) and t >= sellos_t[i]:
            k = rebote(prog(t, sellos_t[i], 0.35))
            rr = r * k
            d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=ROSA + (a,))
            check(d, cx, cy, rr, BLANCO + (a,))
        elif i == 9:
            regalo(d, cx, cy + 4, r * .8, ROSA + (a,))
    d.text((x0 + 40, y + alto - 70), "10 sellos = Manicura GRATIS", font=BOLD(30), fill=TEXTO + (a,))
    base.alpha_composite(c)


def confeti(base, t, ini):
    if t < ini:
        return
    rnd = random.Random(7)
    c = capa()
    d = ImageDraw.Draw(c)
    colores = [ROSA, (255, 196, 0), (120, 200, 255), (140, 90, 220), VERDE]
    for _ in range(90):
        x = rnd.uniform(0, W)
        vy = rnd.uniform(380, 700)
        dt = t - ini
        y = -40 + vy * dt - rnd.uniform(0, 300)
        x += math.sin(dt * 4 + rnd.uniform(0, 6)) * 30
        if -20 < y < H:
            s = rnd.uniform(8, 16)
            d.rectangle([x, y, x + s, y + s * .6], fill=rnd.choice(colores) + (255,))
    base.alpha_composite(c)


def burbuja(base, t, ini, y, txt):
    p = ease_out(prog(t, ini, 0.4))
    if p <= 0:
        return y
    c = capa()
    d = ImageDraw.Draw(c)
    fnt = NORMAL(27)
    lineas, actual = [], ""
    for w_ in txt.split():
        prueba = (actual + " " + w_).strip()
        if d.textlength(prueba, font=fnt) <= 420:
            actual = prueba
        else:
            lineas.append(actual)
            actual = w_
    lineas.append(actual)
    alto = 30 + len(lineas) * 36
    x0 = 130 - (1 - p) * 60
    a = int(255 * p)
    d.rounded_rectangle([x0, y, x0 + 470, y + alto], 22, fill=(220, 248, 198, a))
    for i, ln in enumerate(lineas):
        d.text((x0 + 22, y + 14 + i * 36), ln, font=fnt, fill=TEXTO + (a,))
    base.alpha_composite(c)
    return y + alto + 22


def telefono(base, y0):
    d = ImageDraw.Draw(base)
    d.rounded_rectangle([100, y0, W - 100, y0 + 860], 60, fill=(25, 20, 30))
    d.rounded_rectangle([116, y0 + 16, W - 116, y0 + 844], 48, fill=(236, 229, 221))
    d.rounded_rectangle([116, y0 + 16, W - 116, y0 + 120], 48, fill=(7, 94, 84))
    d.rectangle([116, y0 + 80, W - 116, y0 + 120], fill=(7, 94, 84))
    d.ellipse([140, y0 + 40, 196, y0 + 96], fill=ROSA)
    d.text((153, y0 + 47), SALON[:1], font=BOLD(30), fill=BLANCO)
    d.text((212, y0 + 48), SALON, font=BOLD(30), fill=BLANCO)


def chip(base, t, ini, y, txt):
    p = ease_out(prog(t, ini, 0.45))
    if p <= 0:
        return
    c = capa()
    d = ImageDraw.Draw(c)
    x = 70 + (1 - p) * W
    d.rounded_rectangle([x, y, x + W - 140, y + 104], 52, fill=BLANCO + (240,))
    d.ellipse([x + 22, y + 22, x + 82, y + 82], fill=ROSA)
    check(d, x + 52, y + 52, 30, BLANCO)
    d.text((x + 104, y + 30), txt, font=BOLD(34), fill=TEXTO)
    base.alpha_composite(c)


# ---------- escenas ----------

def fotograma(t):
    if t < 3.0:  # gancho
        img = FONDO_OSC.convert("RGBA")
        k = rebote(prog(t, 0.1, 0.5))
        if k > 0:
            c = capa()
            texto_centrado(ImageDraw.Draw(c), 430, "¿Tus clientas no vuelven?", NEGRA(int(92 * k) or 1), BLANCO)
            img.alpha_composite(c)
        titulo(img, t, 1.3, "…y se van con la competencia", 760, BOLD(40), (255, 200, 220))
    elif t < 11.0:  # tarjeta de sellos
        img = FONDO_CLARO.convert("RGBA")
        txt = "Cada servicio = 1 sello" if t < 7.6 else "Al llegar a 10…"
        ini = 3.1 if t < 7.6 else 7.6
        titulo(img, t, ini, txt, 150, NEGRA(64), ROSA_OSC)
        sellos = [3.9 + i * 0.38 for i in range(7)] + [7.9, 8.2, 8.5]
        tarjeta(img, t, 400, sellos, 3.3)
        if t >= 8.9:
            k = rebote(prog(t, 8.9, 0.45))
            c = capa()
            d = ImageDraw.Draw(c)
            bw, bh = 560 * k, 150 * k
            cx, cy = W / 2, 1010
            d.rounded_rectangle([cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2], int(40 * k) or 1, fill=ROSA)
            if k > 0.6:
                texto_centrado(d, cy - 62, "¡PREMIO!", NEGRA(54), BLANCO)
                texto_centrado(d, cy + 2, "Manicura GRATIS", BOLD(40), BLANCO)
            img.alpha_composite(c)
            confeti(img, t, 8.9)
    elif t < 15.5:  # WhatsApp
        img = FONDO_CLARO.convert("RGBA")
        titulo(img, t, 11.1, "Y les escribes por WhatsApp con un toque", 70, NEGRA(52), ROSA_OSC)
        telefono(img, 330)
        y = 480
        y = burbuja(img, t, 11.8, y, "¡Hola Marta! Bienvenida. Tu cupón de 10% para tu primer servicio: ANA-2481")
        y = burbuja(img, t, 12.9, y, "Ya pasaron 15 días de tu manicura. ¿Te agendamos tu próxima cita?")
        burbuja(img, t, 14.0, y, "¡Feliz cumpleaños! Te regalamos 10% en tu lavado esta semana")
    elif t < 19.5:  # resumen
        img = FONDO_OSC.convert("RGBA")
        titulo(img, t, 15.6, "Tu salón, en piloto automático", 170, NEGRA(62))
        for i, txt in enumerate(["Cupón de bienvenida", "Recordatorio a los 15 días",
                                 "Regalo de cumpleaños", "Tarjeta de sellos"]):
            chip(img, t, 16.1 + i * 0.5, 470 + i * 140, txt)
    else:  # llamada a la acción
        img = FONDO_OSC.convert("RGBA")
        k = rebote(prog(t, 19.6, 0.5))
        if k > 0:
            c = capa()
            texto_centrado(ImageDraw.Draw(c), 330, "Clientas que vuelven.", NEGRA(int(84 * k) or 1), BLANCO)
            img.alpha_composite(c)
        titulo(img, t, 20.4, "Pide tu demo GRATIS", 640, BOLD(48), (255, 200, 220))
        p = rebote(prog(t, 21.0, 0.45))
        if p > 0:
            c = capa()
            d = ImageDraw.Draw(c)
            txt = f"WhatsApp {WHATSAPP}" if WHATSAPP else "Escríbeme por WhatsApp"
            bw, bh = 600 * p, 120 * p
            d.rounded_rectangle([W / 2 - bw / 2, 820 - bh / 2, W / 2 + bw / 2, 820 + bh / 2], int(60 * p) or 1,
                                fill=VERDE)
            if p > 0.7:
                texto_centrado(d, 795, txt, BOLD(42), BLANCO)
            img.alpha_composite(c)
        titulo(img, t, 21.8, "o comenta DEMO", 960, BOLD(40), BLANCO)
    return img.convert("RGB")


def main():
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20",
           "-movflags", "+faststart", SALIDA]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    total = int(DURACION * FPS)
    for n in range(total):
        proc.stdin.write(fotograma(n / FPS).tobytes())
    proc.stdin.close()
    proc.wait()
    print("Listo:", SALIDA)


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1:  # python anuncio.py 9.5  → guarda ese fotograma en PNG para revisarlo
        for s in sys.argv[1:]:
            fotograma(float(s)).save(os.path.join(os.path.dirname(SALIDA), f"muestra_{s}.png"))
    else:
        main()
