"""Acta, comparación con el caso, historias y entorno de pruebas del profesor."""
import re

import pytest

from reviewer import comprension as co, entrevista as en
from tests.test_caso import ejemplo
from tests.test_entrevista import IA, curso, libre, reservar  # noqa: F401
from tests.test_grupos import app, con_base, sql  # noqa: F401

DICHO = ["Buenas.", "Si no la devuelve, no le presto otra bicicleta. Así de simple."]


class Comparador:
    """Doble del proveedor para las comparaciones."""
    disponible = True

    def __init__(self, *elementos, falla=None):
        self.elementos, self.falla, self.enviado = list(elementos), falla, []

    def json(self, usuario, sistema="", **_):
        self.enviado.append(usuario)
        if self.falla:
            raise RuntimeError(self.falla)
        return {"elementos": self.elementos}


def req(texto="Una persona tiene un solo préstamo activo", tipo="regla", sustento="No le presta otra"):
    return {"tipo": tipo, "texto": texto, "sustento": sustento}


def cotejar(ia, *reqs, **k):
    return co.cotejar_acta(ejemplo(), "S1", {**co.VACIA, "requisitos": list(reqs or [req()])}, DICHO, k.pop("gente", []), llm=ia, **k)


# ---------------------------------------------------------------- sin base
def test_la_cita_del_cliente_se_comprueba_en_la_transcripcion():
    e = {"n": 1, "hechos": [{"id": "S1-RN-01", "nivel": "completo"}], "respaldo": True}
    assert cotejar(Comparador({**e, "cita": "no le presto otra BICICLETA"}))[0]["respaldo"] is True
    inventada = cotejar(Comparador({**e, "cita": "tiene que pagar una multa enorme"}))[0]
    assert inventada["respaldo"] is None and inventada["cita"] == ""
    assert cotejar(Comparador({**e, "cita": "", "respaldo": False}))[0]["respaldo"] is False


def test_se_descarta_lo_que_no_es_del_caso():
    malos = [{"id": "NO", "nivel": "completo"}, {"id": "S1-RN-01", "nivel": "genial"}, {"id": 3}, "x", {"id": "S1-RN-02", "nivel": ["completo"]}, {"id": "S1-RN-02", "nivel": "parcial"}]
    r = cotejar(Comparador({"n": 1, "hechos": malos, "nota": 5}, {"n": 99}, {"n": True}, "x"), req(), req())
    assert r[0]["hechos"] == [{"id": "S1-RN-02", "nivel": "parcial"}] and r[0]["nota"] == ""
    assert "no evaluó" in r[1]["nota"]


def test_se_conserva_lo_que_corrigio_el_profesor():
    mio = {"hechos": [], "respaldo": False, "cita": "", "nota": "", "por": "profe"}
    ia = Comparador({"n": 1, "hechos": [{"id": "S1-RN-02", "nivel": "completo"}], "respaldo": False})
    r = cotejar(ia, req("Primero corregido"), req("Segundo libre"), anterior=[mio, {**mio, "por": "ia"}])
    assert r[0] == mio and r[1]["hechos"][0]["id"] == "S1-RN-02"
    assert "Primero corregido" not in ia.enviado[0]


def test_muchos_requisitos_van_por_lotes_y_en_orden():
    class Eco:
        disponible = True

        def json(self, usuario, **_):
            return {"elementos": [{"n": int(n), "hechos": [], "respaldo": False, "nota": x} for n, x in re.findall(r"^(\d+)\. .*?req(\d+)", usuario, re.M)]}
    assert [x["nota"] for x in cotejar(Eco(), *[req(f"req{i}") for i in range(30)])] == [str(i) for i in range(30)]


def test_no_salen_los_nombres_y_las_fallas_se_informan():
    ia = Comparador({"n": 1})
    cotejar(ia, req("Ana Pérez puede prestar"), gente=[{"login": "ana.perez", "nombre": "Ana Pérez", "github": None}])
    assert "Ana" not in ia.enviado[0] and "Estudiante A puede prestar" in ia.enviado[0]
    for mala in (Comparador(falla="500"), Comparador()):
        with pytest.raises(co.Fallo):
            cotejar(mala)


def test_medida_y_mejor_nivel():
    assert co.medible(req(tipo="no_funcional", texto="En 2 segundos")) and co.medible(req(tipo="no_funcional", texto="Rápido")) is False and co.medible(req()) is None
    assert co.mejor([{"hechos": [{"id": "a", "nivel": "contrario"}]}, {"hechos": [{"id": "a", "nivel": "parcial"}]}]) == {"a": "parcial"}


def test_historias_del_repo(monkeypatch):
    base = {"body": "", "labels": [], "state": "open", "type": None}
    crudas = [{**base, "number": 1, "title": "HU-1 Prestar"}, {**base, "number": 2, "title": "Daily 3/2"}, {**base, "number": 3, "title": "HU por PR", "pull_request": {}},
              {**base, "number": 4, "title": "Prestar", "body": "Como estudiante quiero una bici"}, {**base, "number": 5, "title": "HU del agente", "labels": [{"name": "fis-reviewer"}]}]
    monkeypatch.setattr("reviewer.github.GitHub.paginate", lambda *a, **k: crudas)
    assert [x["numero"] for x in co.leer_historias("o/r", {})] == [1, 4]


# ---------------------------------------------------------------- con base
FORM = {"resumen": "El préstamo se controla a mano y se pierden bicicletas.", "contradicciones": "", "pendientes": "Nada",
        "tipo": ["regla", "no_funcional", "funcional"], "texto": ["Una persona tiene un solo préstamo activo", "El sistema debe ser rápido", ""],
        "sustento": ["No le presta otra", "Se hace fila", ""]}


@pytest.fixture
def terminada(curso, monkeypatch):
    """La entrevista de Ana ya terminó, con un hecho obtenido."""
    profe, ana, luisa = curso
    monkeypatch.setattr(en, "DeepSeek", lambda: IA([("S1-RN-01", "precisa")], DICHO[1]))
    assert reservar(ana, libre(ana)).status_code == 302
    sql("UPDATE sim.citas SET inicio = now() - interval '5 min', fin = now() + interval '55 min', cierre = now() + interval '55 min' RETURNING id")
    ana.post("/entrevistas/1/preguntar", texto="¿Cuántas puede tener una persona?")
    return profe, ana, luisa


def acta(nav, accion="entregar", rev=0, **cambios):
    return nav.post("/entrevistas/1/acta", accion=accion, rev=str(rev), **{**FORM, **cambios})


@con_base
def test_acta_borrador_entrega_y_plazo(terminada):
    profe, ana, luisa = terminada
    assert ana.get("/entrevistas/1/acta").status_code == 302  # todavía en curso
    assert acta(ana).status_code == 302 and sql("SELECT count(*) FROM sim.actas") == [(0,)]
    ana.post("/entrevistas/1/terminar", confirmar="1")
    assert "pendiente" in ana.get("/entrevistas").text and "Escribir el acta" in ana.get("/entrevistas/1").text
    # Nadie de otro equipo la ve ni la escribe; el personal va a su página.
    assert luisa.get("/entrevistas/1/acta").status_code == 404 and acta(luisa).status_code == 404
    assert profe.get("/entrevistas/1/acta").headers["Location"].endswith("simulador/citas/1/acta")
    assert "todavía no la ha entregado" in profe.get("/simulador/citas/1/acta").text
    # Un borrador incompleto se guarda, pero no se entrega.
    r = acta(ana, sustento=["", "", ""])
    assert r.status_code == 400 and "Requisito 1: falta qué dijo" in r.text and "quedó guardado" in r.text
    assert sql("SELECT entregada IS NULL, rev, jsonb_array_length(contenido->'requisitos') FROM sim.actas") == [(True, 2, 2)]
    # Quien guarda sobre una versión vieja no pisa la de su compañero.
    r = acta(ana, "guardar", rev=0, resumen="Mi texto largo que no se puede perder")
    assert r.status_code == 400 and "Otra persona" in r.text and "Mi texto largo" in r.text and 'name="rev" value="2"' in r.text
    assert acta(ana, rev=2).status_code == 302
    assert sql("SELECT entregada IS NOT NULL, tarde, cotejo_estado FROM sim.actas") == [(True, False, "pendiente")]
    assert "ya entregó" in acta(ana, "guardar", rev=3).text
    # Dentro del plazo se corrige con otra versión; después, solo si el profesor lo permite.
    acta(ana, "corregir")
    assert "vale la anterior" in ana.get("/entrevistas/1/acta").text
    assert acta(ana, rev=1).status_code == 302
    sql("UPDATE sim.citas SET inicio = inicio - interval '9 days', fin = fin - interval '9 days', cierre = cierre - interval '9 days', cerrada = cerrada - interval '9 days' RETURNING id")
    acta(ana, "corregir")
    assert sql("SELECT count(*) FROM sim.actas") == [(2,)]
    assert ana.post("/simulador/citas/1/acta/reabrir").status_code == 403
    profe.post("/simulador/citas/1/acta/reabrir")
    acta(ana, "corregir"), acta(ana, rev=1)
    assert sql("SELECT version, tarde, reabierta FROM sim.actas ORDER BY version") == [(1, False, False), (2, False, True), (3, False, False)]


@con_base
def test_acta_tardia(terminada):
    _, ana, _ = terminada
    sql("UPDATE sim.citas SET inicio = now() - interval '9 days', fin = now() - interval '8 days', cierre = now() - interval '8 days' RETURNING id")
    assert "vencida" in ana.get("/entrevistas").text and "ya venció" in ana.get("/entrevistas/1/acta").text
    acta(ana)
    assert sql("SELECT tarde FROM sim.actas") == [(True,)] and "entregada tarde" in ana.get("/entrevistas").text


@con_base
def test_comparacion_correccion_y_matriz(terminada, monkeypatch):
    import psycopg

    from tests.test_grupos import DSN
    profe, ana, _ = terminada
    ana.post("/entrevistas/1/terminar", confirmar="1")
    acta(ana)
    ia = Comparador({"n": 1, "hechos": [{"id": "S1-RN-01", "nivel": "completo"}], "respaldo": True, "cita": "no le presto otra", "nota": ""},
                    {"n": 2, "hechos": [], "respaldo": False, "cita": "", "nota": "Nadie habló de rapidez."})
    monkeypatch.setattr(co, "DeepSeek", lambda: ia)
    # El trabajador la compara sin que nadie lo pida y no repite.
    with psycopg.connect(DSN, autocommit=True) as con:
        assert co.atender(con) is True and co.atender(con) is False
    pagina = profe.get("/simulador/citas/1/acta").text
    for x in ("bien registrado", "sin respaldo en la entrevista", "Nadie habló de rapidez.", "sin medida", "no le presto otra"):
        assert x in pagina, x
    referencia = next(h["referencia"] for h in ejemplo()["hechos"] if h["id"] == "S1-RN-01")
    assert referencia in pagina
    # Nada de esto llega al equipo.
    for ruta in ("/entrevistas/1/acta", "/entrevistas/1", "/entrevistas"):
        t = ana.get(ruta).text
        assert "S1-RN-01" not in t and referencia not in t and "sin respaldo" not in t and "rapidez" not in t
    for ruta in ("/simulador/citas/1/acta", "/pruebas"):
        assert ana.get(ruta).status_code == 403
    for ruta in ("/simulador/citas/1/acta/comparar", "/simulador/citas/1/acta/1", "/simulador/1/historias", "/simulador/1/historias/1", "/pruebas", "/pruebas/1"):
        assert ana.post(ruta).status_code == 403, ruta
    # La corrección del profesor manda, también al volver a comparar.
    profe.post("/simulador/citas/1/acta/2", hecho=["NO"], nivel=["completo"])
    assert sql("SELECT cotejo->1->>'por' FROM sim.actas") == [("ia",)]
    profe.post("/simulador/citas/1/acta/2", hecho=["S1-RN-02", ""], nivel=["parcial", "completo"], respaldo="no")
    assert profe.post("/simulador/citas/1/acta/9", hecho=[], nivel=[]).status_code == 404
    profe.post("/simulador/citas/1/acta/comparar")
    assert sql("SELECT cotejo->1->>'por', cotejo->1->'hechos'->0->>'id', cotejo_estado FROM sim.actas") == [("profe", "S1-RN-02", "listo")]
    matriz = profe.get("/simulador/1").text
    assert "Escrito sin respaldo" in matriz and "sin obtenerlo en entrevista" in matriz and "acta#q1" in matriz
    assert profe.get("/simulador").status_code == 200
    # Si falla, se informa y se puede repetir.
    ia.falla = "503"
    profe.post("/simulador/citas/1/acta/comparar")
    assert "No se pudo comparar" in profe.get("/simulador/citas/1/acta").text
    assert sql("SELECT cotejo_estado, jsonb_array_length(cotejo) FROM sim.actas") == [("pendiente", 2)]


@con_base
def test_historias(curso, monkeypatch):
    profe, _, _ = curso
    lista = [{"numero": 7, "titulo": "HU <b>Prestar</b>", "cuerpo": "x", "estado": "open"}, {"numero": 8, "titulo": "HU Otra", "cuerpo": "y", "estado": "open"}]
    ia = Comparador({"n": 1, "hechos": [{"id": "S1-RN-01", "nivel": "completo"}]}, {"n": 2, "hechos": []})
    monkeypatch.setattr(co, "DeepSeek", lambda: ia)
    monkeypatch.setattr(co, "leer_historias", lambda repo, cfg: lista)
    profe.post("/simulador/1/historias")
    t = profe.get("/simulador/1").text
    assert "/issues/7" in t and "HU &lt;b&gt;Prestar" in t and "ningún hecho del caso" in t
    # Sin cambios no se vuelve a gastar IA; lo corregido a mano se respeta aunque la historia cambie.
    profe.post("/simulador/1/historias/8", hecho=["S1-RN-02"], nivel=["parcial"])
    profe.post("/simulador/1/historias")
    assert len(ia.enviado) == 1
    lista[:] = [{**lista[1], "cuerpo": "cambió"}]
    profe.post("/simulador/1/historias")
    assert len(ia.enviado) == 1 and sql("SELECT numero, por FROM sim.historias") == [(8, "profe")]


@con_base
def test_entorno_de_pruebas(curso, monkeypatch):
    profe, _, _ = curso
    ia = IA([("S1-RN-01", "toca")], "Tiene que estar <i>al día</i>.")
    monkeypatch.setattr(en, "DeepSeek", lambda: ia)
    assert profe.post("/pruebas", caso="1", sistema="S9", cliente="C1").status_code == 400
    assert profe.post("/pruebas", caso="1", sistema="S1", cliente="C1").headers["Location"].endswith("pruebas/1")
    profe.post("/pruebas/1", texto="¿Cómo prestan?")
    ia.temas = [("S1-RN-01", "precisa")]
    profe.post("/pruebas/1", rapida="Repreguntar")
    t = profe.get("/pruebas/1").text
    assert "S1-RN-01 · mencionado" in t and "S1-RN-01 · obtenido" in t and "&lt;i&gt;al día" in t
    assert "Eres" in t or "Interpretas" in t  # se ve lo que se envió
    assert "estado: mencionado" in ia.selector[1] and [m["role"] for m in ia.cliente[1]] == ["system", "assistant", "user", "assistant", "user"]
    ia.falla = "DeepSeek respondió 401"
    profe.post("/pruebas/1", texto="¿Y ahora?")
    assert "respondió 401" in profe.get("/pruebas/1").text
    assert profe.post("/pruebas/1", texto="").status_code == 400 and profe.get("/pruebas").status_code == 200
    # No deja rastro en lo de los equipos.
    assert sql("SELECT (SELECT count(*) FROM sim.citas), (SELECT count(*) FROM sim.hechos_obtenidos), (SELECT count(*) FROM sim.mensajes)") == [(0, 0, 0)]
