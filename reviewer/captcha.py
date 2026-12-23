"""Captcha del ingreso: una imagen con letras, generada aquí. No usa servicios externos, JavaScript ni cookies de terceros.

El formulario lleva un pase «aleatorio.vencimiento». La respuesta se deduce de él con el secreto del servidor, así que no
viaja en la página ni en la cookie. Cada pase sirve una sola vez (`portal.captchas_usados`).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import io
import os
import random
import secrets
import time

LETRAS = "ACDEFHJKLMNPRTUVWXY3479"  # sin las que se confunden: O/0/Q, I/1, S/5, B/8, G/6, Z/2
LARGO, VIGENCIA = 5, 600  # segundos


def activo() -> bool:
    return os.environ.get("SITIO_CAPTCHA", "1") != "0"


def nuevo() -> str:
    return f"{secrets.token_urlsafe(12)}.{int(time.time()) + VIGENCIA}"


def respuesta(pase: str) -> str:
    h = hmac.new(os.environ["SITIO_SECRETO"].encode(), b"captcha:" + pase.encode(), hashlib.sha256).digest()
    return "".join(LETRAS[b % len(LETRAS)] for b in h[:LARGO])


def correcto(pase: str, texto: str, gastar) -> bool:
    """`gastar(aleatorio)` marca el pase como usado y devuelve si era la primera vez. Se gasta también al fallar."""
    aleatorio, _, vence = pase.partition(".")
    if not (0 < len(aleatorio) <= 32 and aleatorio.isascii() and len(vence) <= 12 and vence.isdecimal() and vence.isascii()):
        return False
    if not 0 <= int(vence) - time.time() <= VIGENCIA or not gastar(aleatorio):
        return False
    return hmac.compare_digest(respuesta(pase).encode(), "".join(texto.upper().split())[:20].encode())


def imagen(pase: str) -> str:
    """PNG de la respuesta como `data:`, con letras giradas, ondas y ruido."""
    from PIL import Image, ImageDraw, ImageFont

    azar, ancho, alto = random.SystemRandom(), 230, 76
    img = Image.new("L", (ancho, alto), 246)
    lapiz = ImageDraw.Draw(img)
    for _ in range(260):
        x, y = azar.randrange(ancho), azar.randrange(alto)
        lapiz.ellipse((x, y, x + azar.randrange(1, 3), y + azar.randrange(1, 3)), fill=azar.randrange(120, 215))
    x = 12
    for letra in respuesta(pase):
        capa = Image.new("L", (58, 66), 0)
        ImageDraw.Draw(capa).text((29, 33), letra, font=ImageFont.load_default(azar.randrange(38, 47)), fill=255, anchor="mm")
        capa = capa.rotate(azar.uniform(-26, 26), resample=Image.Resampling.BICUBIC)
        img.paste(azar.randrange(20, 75), (x + azar.randrange(-5, 4) - 6, azar.randrange(0, 10)), capa)
        x += 42
    for _ in range(3):  # trazos del mismo grosor y tono que las letras
        puntos = [(azar.randrange(0, 25), azar.randrange(8, alto - 8)), (azar.randrange(60, 110), azar.randrange(5, alto - 5)),
                  (azar.randrange(120, 170), azar.randrange(5, alto - 5)), (ancho - azar.randrange(0, 25), azar.randrange(8, alto - 8))]
        lapiz.line(puntos, fill=azar.randrange(50, 110), width=azar.randrange(2, 4), joint="curve")
    dx, dy = azar.uniform(-4, 4), azar.uniform(-4, 4)
    malla = [((a, 0, a + 46, alto), (a + dx * (n % 2), dy * (n % 2), a + dx * ((n + 1) % 2), alto - dy, a + 46 + dx * (n % 2), alto + dy, a + 46 - dx * (n % 2), -dy * (n % 2)))
             for n, a in enumerate(range(0, ancho, 46))]
    img = img.transform(img.size, Image.Transform.MESH, malla, Image.Resampling.BILINEAR, fillcolor=246)
    salida = io.BytesIO()
    img.save(salida, "PNG")
    return "data:image/png;base64," + base64.b64encode(salida.getvalue()).decode()
