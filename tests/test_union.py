"""El simulador es de FIS; cada asignatura conserva su período, sus equipos y sus rúbricas."""
import json

from reviewer import configuracion
from tests.test_entrevista import curso  # noqa: F401
from tests.test_grupos import DSN, Navegador, app, con_base, sql  # noqa: F401


def _valor(clave):
    return sql(f"SELECT valor FROM portal.config WHERE clave = '{clave}'")[0][0]


@con_base
def test_el_simulador_siempre_trabaja_con_fis(curso):
    profe, ana, _ = curso
    assert ">Entrevistas</a>" in profe.get("/").text
    bd = profe.get("/?asignatura=bd").text
    assert "Bases de Datos" in bd and ">Entrevistas</a>" not in bd and ">Pruebas</a>" not in bd
    t = profe.get("/grupos").text  # abrirlo devuelve a FIS, y el selector no apunta a una página de FIS
    assert 'class="asig on" href="./?asignatura=fis"' in t and 'href="./?asignatura=bd"' in t
    t = ana.get("/mi-equipo?asignatura=bd").text
    assert 'class="asig' not in t and "Bases de Datos" not in t and ana.get("/mi-equipo").status_code == 200


@con_base
def test_administrar_una_asignatura_no_toca_la_otra(app):
    profe = Navegador(app, "profe")
    fis, bd = _valor("curso:fis"), _valor("curso:bd")
    profe.get("/admin?asignatura=bd")
    fechas = {f"fecha_{k}": str(v["fecha"]) for k, v in bd["entregas"].items()}
    assert 'name="repo_prefijo" value="' + bd["repo_prefijo"] in profe.get("/admin").text
    profe.post("/admin/curso", curso="Bases II", sigla="BD", org=bd["org"], periodo="2710", repo_prefijo="BD_2710_", **fechas)
    assert _valor("curso:bd")["periodo"] == "2710" and _valor("curso:fis") == fis
    profe.get("/admin?asignatura=fis")
    fechas = {f"fecha_{k}": str(v["fecha"]) for k, v in fis["entregas"].items()}
    profe.post("/admin/curso", curso="FIS", org=fis["org"], periodo="9999", repo_prefijo="X_", **fechas)
    assert (_valor("curso:fis")["periodo"], _valor("curso:fis")["repo_prefijo"]) == (fis["periodo"], fis["repo_prefijo"])
    for ruta in ("/", "/equipos", "/estudiantes", "/ia", "/agil", "/calidad", "/revisiones", "/rubricas", "/reportes", "/agente", "/admin"):
        for a in ("bd", "fis"):
            assert profe.get(f"{ruta}?asignatura={a}").status_code == 200, (ruta, a)
