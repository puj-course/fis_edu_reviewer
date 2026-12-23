"""Grupos, períodos y acceso por rol. Las pruebas con base usan FIS_PG_DSN_PRUEBAS, una base desechable que se borra."""
import copy
import os
import re

import pytest

from reviewer import configuracion, grupos, portal

DSN = os.environ.get("FIS_PG_DSN_PRUEBAS")
con_base = pytest.mark.skipif(not DSN, reason="define FIS_PG_DSN_PRUEBAS con una base desechable")
CLAVE = "clave-de-prueba"


def test_leer_integrantes():
    filas, errores = grupos.leer_integrantes("Ana.Perez; Ana Pérez; @anap; scrum master\n\nluis, Luis Gómez")
    assert not errores
    assert filas[0] == {"login": "ana.perez", "nombre": "Ana Pérez", "github": "anap", "rol": "Scrum Master"}
    assert filas[1]["github"] is None and filas[1]["rol"] == "Desarrollador"
    for malo in ("", "a b; X", "ana", "ana; Ana; mal_github!", "ana; Ana; ; Jefe", "ana; Ana\nana; Otra", "ana; A; x\neva; E; X"):
        assert grupos.leer_integrantes(malo)[1], malo


def _nuevo(cfg, **cambios):
    n = copy.deepcopy(configuracion.sin_rubricas(cfg))
    n.update({"periodo": "2710", "repo_prefijo": "FIS_2710_", **cambios})
    for k, f in zip(sorted(n["entregas"]), ("2027-03-05", "2027-04-16", "2027-05-21")):
        n["entregas"][k]["fecha"] = f
    return n


def test_validar_periodo_nuevo():
    cfg = configuracion.desde_yaml()
    assert configuracion.validar_periodo_nuevo(cfg, _nuevo(cfg), []) == []
    assert configuracion.validar_periodo_nuevo(cfg, _nuevo(cfg), ["2710"])
    assert configuracion.validar_periodo_nuevo(cfg, _nuevo(cfg, periodo=cfg["periodo"]), [])
    assert configuracion.validar_periodo_nuevo(cfg, _nuevo(cfg, repo_prefijo="FIS_"), [])
    mal = _nuevo(cfg)
    mal["entregas"]["entrega1"]["fecha"] = "2027-12-01"
    assert configuracion.validar_periodo_nuevo(cfg, mal, [])


@pytest.fixture
def app(monkeypatch):
    import psycopg

    with psycopg.connect(DSN, autocommit=True) as con:
        con.execute("DROP SCHEMA IF EXISTS sim, portal, fis CASCADE")
    monkeypatch.setenv("FIS_PG_DSN", DSN)
    monkeypatch.setenv("SITIO_SECRETO", "secreto-de-prueba")
    monkeypatch.setenv("SITIO_PASSWORD", CLAVE)
    monkeypatch.setenv("SITIO_USUARIO", "profe")
    monkeypatch.setenv("SITIO_CAPTCHA", "0")  # tiene sus propias pruebas en test_seguridad.py
    monkeypatch.setattr(portal, "ITERACIONES", 1000)
    monkeypatch.setattr(portal, "repos_del_periodo", lambda cfg: ([], None))
    monkeypatch.setattr(portal.hash_clave, "__defaults__", (1000,))
    return portal.crear_app()


class Navegador:
    def __init__(self, app, usuario=None, clave=CLAVE):
        self.c = app.test_client()
        if usuario:
            self.c.get("/ingresar")
            assert self.post("/ingresar", usuario=usuario, clave=clave).status_code == 302, usuario

    def get(self, ruta):
        return self.c.get(ruta)

    def post(self, ruta, **datos):
        with self.c.session_transaction() as s:
            datos["csrf"] = s.get("csrf", "")
        return self.c.post(ruta, data=datos)


def sql(consulta, *args):
    import psycopg

    with psycopg.connect(DSN, autocommit=True) as con:
        cur = con.execute(consulta, args)
        return cur.fetchall() if cur.description else []


def crear(app):
    """Profesor con 5 grupos y una estudiante en G1. Devuelve (profesor, clave de la estudiante)."""
    profe = Navegador(app, "profe")
    assert profe.post("/grupos", clase="1204", cantidad="5").status_code == 302
    resp = profe.post("/grupos/1/integrantes", lista="ana.perez; Ana Pérez; anap; Scrum Master")
    return profe, re.search(r"<td>ana\.perez</td><td><code>([^<]+)</code>", resp.text).group(1)


@con_base
def test_la_configuracion_guardada_no_se_pisa(app):
    profe = Navegador(app, "profe")
    assert profe.post("/admin/curso", curso="Curso editado", org="puj-course").status_code == 302
    for ruta in ("/", "/admin", "/rubricas"):
        assert profe.get(ruta).status_code == 200
    assert sql("SELECT valor->>'curso' FROM portal.config WHERE clave = 'curso:fis'") == [("Curso editado",)]


@con_base
def test_grupos_e_integrantes(app):
    profe, _ = crear(app)
    assert sql("SELECT codigo, repo FROM sim.equipos ORDER BY id")[4] == ("G5", "puj-course/FIS_2630_1204_G5")
    profe.post("/grupos", clase="1204", cantidad="5")
    assert sql("SELECT count(*) FROM sim.equipos") == [(5,)]
    # Un estudiante no cabe en dos grupos, y un error no deja nada a medias.
    r = profe.post("/grupos/2/integrantes", lista="nuevo; Nuevo\nana.perez; Ana Pérez")
    assert r.status_code == 400 and "ya está en 1204 G1" in r.text
    assert sql("SELECT count(*) FROM portal.usuarios WHERE login = 'nuevo'") == [(0,)]
    assert profe.post("/grupos/2/integrantes", lista="otro; Otro; ANAP").status_code == 400
    # Una cuenta de profesor nunca se convierte en estudiante.
    assert profe.post("/grupos/2/integrantes", lista="profe; Profe").status_code == 400
    assert sql("SELECT rol FROM portal.usuarios WHERE login = 'profe'") == [("admin",)]
    profe.post("/grupos/1/eliminar")
    assert sql("SELECT count(*) FROM sim.equipos WHERE id = 1") == [(1,)]


@con_base
def test_estudiante_solo_ve_lo_suyo(app):
    profe, clave = crear(app)
    profe.post("/grupos/2/integrantes", lista="eva; Eva Secreta")
    ana = Navegador(app, "ana.perez", clave)
    assert ana.get("/").headers["Location"] == "mi-equipo"
    pagina = ana.get("/mi-equipo")
    assert pagina.status_code == 200 and "Ana Pérez" in pagina.text and "Eva Secreta" not in pagina.text
    assert "Panorama" not in pagina.text and "Rúbricas" not in pagina.text
    assert ana.get("/cuenta").status_code == 200
    # nginx usa esta respuesta para abrir Metabase y SonarQube.
    assert ana.get("/_sesion").status_code == 403
    assert profe.get("/_sesion").status_code == 204
    assert Navegador(app).get("/_sesion").status_code == 401
    # Todas las rutas del portal, presentes y futuras, salvo las permitidas.
    libres = portal.PAGINAS_ESTUDIANTE | {"ingresar", "salud", "sesion", "favicon", "panorama"}
    probadas = 0
    for regla in app.url_map.iter_rules():
        if regla.endpoint in libres:
            continue
        ruta = re.sub(r"<int:\w+>", "1", str(regla))
        ruta = re.sub(r"<\w+>", "x", ruta)
        for metodo in regla.methods - {"HEAD", "OPTIONS"}:
            resp = ana.get(ruta) if metodo == "GET" else ana.post(ruta)
            assert resp.status_code == 403, (metodo, ruta, resp.status_code)
            probadas += 1
    assert probadas > 25


@con_base
def test_monitor_consulta_pero_no_edita(app):
    profe, _ = crear(app)
    texto = profe.post("/admin/usuarios", login="monitor", nombre="Monitor", rol="colega")
    assert texto.status_code == 302
    clave = re.search(r"<code>([^<]+)</code>", profe.get("/admin").text).group(1)
    mon = Navegador(app, "monitor", clave)
    assert mon.get("/grupos").status_code == 200 and mon.get("/grupos/1").status_code == 200
    for ruta in ("/grupos", "/grupos/1", "/grupos/1/integrantes", "/grupos/1/quitar", "/grupos/1/eliminar", "/periodos/nuevo"):
        assert mon.post(ruta).status_code == 403, ruta


@con_base
def test_cambio_de_periodo(app):
    profe, clave = crear(app)
    sql("INSERT INTO fis.corridas (con_ia) VALUES (false)")
    sql("""INSERT INTO fis.revisiones (corrida_id, repo, equipo, entrega, entrega_nombre, hasta, integrantes)
           VALUES (1, 'puj-course/FIS_2630_1204_G1', 'FIS_2630_1204_G1', 'entrega1', 'Primera entrega', '2026-09-04', 1)""")
    ana = Navegador(app, "ana.perez", clave)
    fechas = {"fecha_entrega1": "2027-03-05", "fecha_entrega2": "2027-04-16", "fecha_entrega3": "2027-05-21"}
    assert profe.post("/periodos/nuevo", periodo="2710", prefijo="FIS_2710_", **fechas).status_code == 400  # sin confirmar
    assert profe.post("/periodos/nuevo", periodo="2710", prefijo="FIS_2710_", confirmar="1", **fechas).status_code == 302
    assert ana.get("/mi-equipo").status_code == 302  # su sesión se cerró
    for ruta in ("/", "/equipos", "/agil", "/calidad", "/ia", "/estudiantes", "/revisiones", "/rubricas", "/grupos", "/agente"):
        r = profe.get(ruta)
        assert r.status_code == 200 and "FIS_2630_1204_G1" not in r.text, ruta
    # El período anterior se consulta, pero no se edita.
    profe.post("/periodos/ver", periodo="2630")
    assert "FIS_2630_1204_G1" in profe.get("/equipos").text
    assert "Ana Pérez" in profe.get("/grupos/1").text
    assert profe.post("/grupos/1", repo="a/b").status_code == 403
    profe.post("/periodos/ver")
    # Quien repite recupera el acceso con una contraseña nueva.
    profe.post("/grupos", clase="1300", cantidad="1")
    nuevo = sql("SELECT id FROM sim.equipos WHERE periodo = '2710'")[0][0]
    r = profe.post(f"/grupos/{nuevo}/integrantes", lista="ana.perez; Ana Pérez; anap")
    otra = re.search(r"<td>ana\.perez</td><td><code>([^<]+)</code>", r.text).group(1)
    assert otra != clave and "1300" in Navegador(app, "ana.perez", otra).get("/mi-equipo").text
