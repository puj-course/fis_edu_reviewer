"""Arranca la copia de pruebas: crea los datos inventados la primera vez y sirve el portal y las comparaciones.

Crea cuatro grupos con un estudiante cada uno, publica el caso (salida/caso_electoral.yaml o, si no está, el ejemplo) y
deja al G1 con una entrevista abierta y otra terminada, lista para escribir el acta. No usa datos reales ni GitHub.
"""
import datetime as dt
import io
import json
import os
import re
import secrets
import sys
import threading
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
os.chdir(RAIZ)
sys.path[:0] = [str(RAIZ), str(RAIZ / "deploy" / "pruebas")]

import psycopg

DSN, CUENTAS = os.environ["FIS_PG_DSN"], Path("salida/cuentas_prueba.txt")
if not re.search(r"@(base|127\.0\.0\.1|localhost):", DSN):
    sys.exit("La copia de pruebas solo usa una base local.")
CLAVE = secrets.token_urlsafe(9)
os.environ.update(SITIO_USUARIO="profe", SITIO_PASSWORD=CLAVE, SITIO_SECRETO=secrets.token_hex(16))
os.environ.setdefault("TZ", "America/Bogota")

from reviewer import captcha, comprension, entrevista, portal

CON_IA = bool(os.environ.get("DEEPSEEK_API_KEY"))
if not CON_IA:
    from doble import Doble

    entrevista.DeepSeek = comprension.DeepSeek = Doble
GENTE = [("ana.perez", "Ana Pérez (inventada)"), ("luis.gomez", "Luis Gómez (inventado)"), ("sara.rojas", "Sara Rojas (inventada)"), ("juan.vega", "Juan Vega (inventado)")]


def sin_github(cfg):
    return [{"repo": f"puj-course/{cfg['repo_prefijo']}1204_G{i}", "equipo": f"{cfg['repo_prefijo']}1204_G{i}", "push": None, "excluido": False} for i in range(1, 5)], None


def historias(repo, cfg):
    """Historias inventadas, en lugar de las del repo."""
    return [{"numero": 1, "titulo": "HU-01 Asignar una mesa con cupo", "estado": "open", "cuerpo": "Como funcionario quiero que una mesa llena rechace la siguiente persona sin afectar a quien ya tenía cupo."},
            {"numero": 2, "titulo": "HU-02 Iniciar sesión con huella", "estado": "open", "cuerpo": "Como usuario quiero ingresar con mi huella digital para no recordar una contraseña."}]


portal.repos_del_periodo, comprension.leer_historias = sin_github, historias


def sembrar(app) -> None:
    nav = app.test_client()

    def enviar(ruta, **datos):
        with nav.session_transaction() as s:
            datos["csrf"] = s.get("csrf", "")
        r = nav.post(ruta, data=datos)
        assert r.status_code < 400, (ruta, r.status_code)
        return r

    pase = re.search(r'name="pase" value="([^"]+)"', nav.get("/ingresar").text)[1]
    enviar("/ingresar", usuario="profe", clave=CLAVE, pase=pase, captcha=captcha.respuesta(pase))
    origen = Path("salida/caso_electoral.yaml")
    datos = (origen if origen.exists() else Path("config/caso_ejemplo.yaml")).read_bytes()
    enviar("/casos", archivo=(io.BytesIO(datos), "caso.yaml"))
    enviar("/casos/1/publicar", confirmar="1")
    enviar("/grupos", clase="1204", cantidad="4")
    cuentas = [("profesor", "profe", CLAVE)]
    with psycopg.connect(DSN, autocommit=True) as con:
        cfg, caso = con.execute("SELECT valor FROM portal.config WHERE clave = 'curso:fis'").fetchone()[0], con.execute("SELECT contenido FROM sim.casos").fetchone()[0]
        sistemas = [s["id"] for s in caso["sistemas"]]
        for n, (login, nombre) in enumerate(GENTE, 1):
            enviar(f"/grupos/{n}", repo=f"puj-course/{cfg['repo_prefijo']}1204_G{n}", sistema=sistemas[(n - 1) % len(sistemas)], activo="1")
            pagina = enviar(f"/grupos/{n}/integrantes", lista=f"{login}; {nombre}; ; Scrum Master").text
            cuentas.append((f"estudiante del G{n}", login, re.search(r"<td><code>([^<]+)</code>", pagina)[1]))
        cfg["simulador"] = {**entrevista.REGLAS, **(cfg.get("simulador") or {}), "inicio": dt.date.today().isoformat()}
        con.execute("UPDATE portal.config SET valor = %s::jsonb WHERE clave = 'curso:fis'", (json.dumps(cfg),))
        ejemplo_de_citas(con, caso, sistemas[0], cfg["periodo"])
    CUENTAS.parent.mkdir(exist_ok=True)
    CUENTAS.write_text("Copia de pruebas: http://127.0.0.1:8791\n\n" + "\n".join(f"{q:20} usuario: {u:12} clave: {c}" for q, u, c in cuentas) + "\n", encoding="utf-8")


def ejemplo_de_citas(con, caso, sistema, periodo) -> None:
    """Para el G1: una entrevista terminada hace una hora y otra abierta por ocho horas, con dos clientes distintos."""
    s = next(x for x in caso["sistemas"] if x["id"] == sistema)
    conocidos = sorted(caso["clientes"], key=lambda c: -len([h for h in entrevista.temas_de(caso, sistema, c["id"]) if h["importancia"] == "esencial"]))
    preguntas = json.dumps([f"Pregunta preparada {n}" for n in range(1, 6)])
    for cliente, desde, hasta in ((conocidos[0], "-2 hours", "-1 hours"), (conocidos[1], "-1 minutes", "8 hours")):
        cita = con.execute("""INSERT INTO sim.citas (equipo_id, periodo, sistema, cliente, inicio, fin, cierre, objetivo, preguntas, creada_por)
            VALUES (1, %s, %s, %s, now() + %s::interval, now() + %s::interval, now() + %s::interval, 'Entrevista de ejemplo de la copia de pruebas', %s::jsonb, 'ana.perez') RETURNING id""",
            (str(periodo), sistema, cliente["id"], desde, hasta, hasta, preguntas)).fetchone()[0]
        if desde != "-2 hours":
            continue  # la abierta empieza de cero: el cliente saluda cuando entra el equipo
        con.execute("UPDATE sim.citas SET abierta = inicio WHERE id = %s", (cita,))
        con.execute("INSERT INTO sim.asistencias (cita_id, login) VALUES (%s, 'ana.perez')", (cita,))
        con.execute("INSERT INTO sim.mensajes (cita_id, de, texto) VALUES (%s, 'cliente', %s)", (cita, entrevista.saludo(cliente, dt.datetime.now())))
        con.execute("INSERT INTO sim.mensajes (cita_id, de, login, texto, clase) VALUES (%s, 'equipo', 'ana.perez', 'Mucho gusto. Soy Ana, la Scrum Master del equipo.', 'otra')", (cita,))
        con.execute("INSERT INTO sim.mensajes (cita_id, de, texto) VALUES (%s, 'cliente', %s)", (cita, "Mucho gusto, Ana. " + s["por_cliente"].get(cliente["id"], {}).get("apertura", "")))
        for h in [x for x in entrevista.temas_de(caso, sistema, cliente["id"]) if x["importancia"] == "esencial"][:4]:
            for texto, respuesta, nivel in (("¿Cómo funciona eso hoy?", h["respuesta_vaga"], "mencionado"), ("¿Nos puede dar un ejemplo?", h["lo_que_dice"], "obtenido")):
                m = con.execute("INSERT INTO sim.mensajes (cita_id, de, login, texto, clase) VALUES (%s, 'equipo', 'ana.perez', %s, %s) RETURNING id",
                                (cita, texto, "abierta" if nivel == "mencionado" else "seguimiento")).fetchone()[0]
                con.execute("INSERT INTO sim.mensajes (cita_id, de, texto) VALUES (%s, 'cliente', %s)", (cita, respuesta))
                con.execute("INSERT INTO sim.hechos_obtenidos (cita_id, hecho, nivel, mensaje_id) VALUES (%s, %s, %s, %s)", (cita, h["id"], nivel, m))


def comparar_actas() -> None:
    while True:
        try:
            with psycopg.connect(DSN, autocommit=True) as con:
                while comprension.atender(con):
                    pass
        except Exception as e:
            print(f"Comparación de actas: {type(e).__name__}: {e}", flush=True)
        time.sleep(5)


app = portal.crear_app()
with psycopg.connect(DSN) as c:
    nueva = not c.execute("SELECT 1 FROM sim.equipos LIMIT 1").fetchone()
if nueva:
    sembrar(app)
threading.Thread(target=comparar_actas, daemon=True).start()
print(f"\nListo: http://127.0.0.1:8791 · cuentas en {CUENTAS} · {'IA real' if CON_IA else 'sin clave de IA: responde un doble'}\n", flush=True)
app.run("0.0.0.0" if "@base:" in DSN else "127.0.0.1", 8791, threaded=True)
