"""El profesor actúa como un grupo: mismas páginas que un equipo, sin reservar y sin tocar nada del período real."""
import re

from reviewer import comprension as co, entrevista as en
from tests.test_acta import DICHO, FORM, Comparador
from tests.test_entrevista import IA, curso, libre, reservar  # noqa: F401
from tests.test_grupos import app, con_base, sql  # noqa: F401


@con_base
def test_recorrido_completo_como_grupo(curso, monkeypatch):
    profe, ana, _ = curso
    ia = IA([("S1-RN-01", "precisa")], DICHO[1])
    monkeypatch.setattr(en, "DeepSeek", lambda: ia)
    equipos = sql("SELECT count(*) FROM sim.equipos")[0][0]
    antes = {r: profe.get(r).text for r in ("/grupos", "/simulador")}
    assert profe.post("/pruebas/grupos", sistema="S9").status_code == 400
    eid = int(profe.post("/pruebas/grupos", sistema="S1").headers["Location"].rsplit("/", 1)[1])
    casa = f"/pruebas/grupos/{eid}"
    assert "Mariana Ríos" in profe.get(casa).text and "P1" in profe.get("/pruebas").text
    # Entra de inmediato, dos veces con el mismo cliente, sin horario ni tope.
    assert profe.post(casa, cliente="NO").status_code == 400
    cid = int(profe.post(casa, cliente="C1", modulo="01").headers["Location"].rsplit("/", 1)[1])
    assert profe.post(casa, cliente="C1").status_code == 302
    # Ve lo del estudiante, elige quién habla y, si quiere, ve lo del profesor.
    sala = profe.get(f"/entrevistas/{cid}").text
    assert "Quién habla" in sala and "Terminar la entrevista" in sala and "Devolver" not in sala
    r = profe.post(f"/entrevistas/{cid}/preguntar", texto="Hola, soy Felipe. ¿Cuántas bicis puede tener alguien?", quien="Felipe Castro")
    assert '<option value="Felipe Castro" selected>' in profe.get("/entrevistas/" + r.headers["Location"].rsplit("/", 1)[1]).text
    papel = ia.cliente[0][0]["content"]
    assert "Te escribe Estudiante" in papel and "Felipe" not in str(ia.cliente) + str(ia.selector)
    como_equipo, como_profe = (profe.get(f"/entrevistas/{cid}/conversacion{x}").text for x in ("", "?ver=profesor"))
    assert "Felipe Castro" in como_equipo and "S1-RN-01" not in como_equipo and "S1-RN-01" in como_profe
    assert "Volver a actuar" in profe.get(f"/entrevistas/{cid}?ver=profesor").text
    profe.post(f"/entrevistas/{cid}/preguntar", texto="Y yo", quien="<x>")
    assert sql(f"SELECT DISTINCT login FROM sim.mensajes WHERE cita_id = {cid} AND de = 'equipo' ORDER BY 1") == [("Felipe Castro",), ("Mariana Ríos",)]
    # El acta se escribe como equipo y se compara como profesor.
    profe.post(f"/entrevistas/{cid}/terminar", confirmar="1")
    assert "Usted actúa como el equipo" in profe.get(f"/entrevistas/{cid}/acta").text
    assert profe.post(f"/entrevistas/{cid}/acta", accion="entregar", rev="0", **FORM).status_code == 302
    monkeypatch.setattr(co, "DeepSeek", lambda: Comparador({"n": 1, "hechos": [{"id": "S1-RN-01", "nivel": "completo"}], "respaldo": True, "cita": "no le presto otra"}, {"n": 2, "hechos": []}))
    profe.post(f"/simulador/citas/{cid}/acta/comparar")
    assert "bien registrado" in profe.get(f"/simulador/citas/{cid}/acta").text
    matriz = profe.get(f"/simulador/{eid}").text
    assert "1 obtenidos, 1 en actas" in matriz and "no tiene repo" in matriz
    assert profe.post(f"/simulador/{eid}/historias").status_code == 404
    # Nada aparece en lo real, y el equipo reserva la misma hora con el mismo cliente.
    quitar = lambda t: re.sub(r'value="[^"]{20,}"', "", t)
    assert {r: quitar(profe.get(r).text) for r in antes} == {r: quitar(t) for r, t in antes.items()}
    assert reservar(ana, libre(ana)).status_code == 302
    # Un estudiante no entra a nada de esto.
    for ruta in ("/pruebas", casa, f"/simulador/{eid}"):
        assert ana.get(ruta).status_code == 403
    for ruta in (f"/entrevistas/{cid}", f"/entrevistas/{cid}/conversacion", f"/entrevistas/{cid}/acta"):
        assert ana.get(ruta).status_code == 404
    assert ana.post(f"/entrevistas/{cid}/preguntar", texto="x", quien="Felipe Castro").status_code == 404
    # Se borra solo lo suyo.
    assert profe.post("/pruebas/grupos/1/borrar", confirmar="1").status_code == 404
    profe.post(casa + "/borrar", confirmar="1")
    assert profe.get(casa).status_code == 404
    assert sql("SELECT (SELECT count(*) FROM sim.citas), (SELECT count(*) FROM sim.mensajes), (SELECT count(*) FROM sim.equipos)") == [(1, 0, equipos)]


@con_base
def test_un_profesor_no_actua_como_un_equipo_real(curso):
    profe, ana, _ = curso
    reservar(ana, libre(ana))
    assert "Quién habla" not in profe.get("/entrevistas/1").text
    assert profe.post("/entrevistas/1/terminar", confirmar="1").status_code == 404
    assert "simulador" in profe.get("/entrevistas/1/acta").headers["Location"]
