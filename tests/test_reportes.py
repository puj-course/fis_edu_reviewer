"""Reportes consolidados (página y PDF) con datos de prueba, sin base de datos."""
import datetime as dt

from reviewer import reportes, sitio


class DatosFalsos:
    """Lo mínimo de `sitio.Datos` que usan los reportes y la página de uso de IA."""

    vacio = False

    def __init__(self):
        hasta = dt.date(2026, 9, 4)
        rev = {"equipo": "BD_X_G1", "repo": "o/BD_X_G1", "entrega": "entrega1", "entrega_nombre": "Modelo — conceptual",
               "hasta": hasta, "desde": dt.date(2026, 8, 1), "pre_nota": 3.8, "peso_cubierto": 0.8, "integrantes": 2}
        self.revisiones = [rev]
        self.rev_eq = {"BD_X_G1": [rev]}
        self.crit_eq = {("BD_X_G1", "entrega1"): [
            {"criterio": "Modelo ER", "peso": 0.5, "tipo": "asistido", "nivel": "Bueno", "puntaje": 4.2, "justificacion_ia": "Completo ≥ 80%"},
            {"criterio": "Sustentación", "peso": 0.2, "tipo": "humano", "nivel": None, "puntaje": None, "justificacion_ia": None}]}
        self.fal_eq = {("BD_X_G1", "entrega1"): [{"verificacion": "Scripts SQL del esquema", "indicador": "0 índice(s) creados"}]}
        aporte = [{"login": l, "entrega": "entrega1", "commits": c, "semanas_activas": s, "semanas_equipo": 4, "issues_cerradas": i,
                   "prs": p, "revisiones": 0, "lineas": 100, "indice_aporte": 1.0, "factor_sugerido": f}
                  for l, c, s, i, p, f in (("ana", 10, 4, 3, 2, 1.0), ("beto", 1, 1, 0, 0, 0.5))]
        self.ap_eq = {"BD_X_G1": aporte}
        self.rec_lg = {a["login"]: [dict(a, entrega_nombre=rev["entrega_nombre"], hasta=hasta)] for a in aporte}
        self.preg_lg = {"beto": [{"entrega": "entrega1", "pregunta": "¿Por qué esa cardinalidad?", "login": "beto"}]}
        self.repo_de = {"BD_X_G1": "o/BD_X_G1"}
        self.equipo_de = {"ana": "BD_X_G1", "beto": "BD_X_G1"}
        self.uso_ia = [{"login": "beto", "equipo": "BD_X_G1", "nivel": "indirecta", "tipo": "archivos_en_bloque",
                        "detalle": "1 commit(s) con 25+ archivos escritos de una vez 🟡", "refs": "eeeeeee", "repo": "o/BD_X_G1"},
                       {"login": "(equipo)", "equipo": "BD_X_G1", "nivel": "directa", "tipo": "config_asistente_ia",
                        "detalle": "Archivos de configuración de Claude Code en el repo.", "refs": "CLAUDE.md", "repo": "o/BD_X_G1"}]
        self.ia_eq = {"BD_X_G1": self.uso_ia}
        self.ia_lg = {"beto": self.uso_ia[:1]}
        self.sen_eq = {"BD_X_G1": [{"login": "beto", "tipo": "ultima_hora", "detalle": "4/5 commits en las últimas 48 horas", "commits": "x"}]}
        self.sen_lg = {"beto": self.sen_eq["BD_X_G1"]}
        self.agil, self.sonar_int, self.sonar_eq, self.actividad = {}, {}, {}, {"BD_X_G1": {"commits": 11}}
        self.revisada = {"BD_X_G1": dt.datetime(2026, 9, 5, 8, 0)}
        self.nombre_entrega = {"entrega1": rev["entrega_nombre"]}
        self.entregas = [("entrega1", rev["entrega_nombre"])]
        self.ent_actual = "entrega1"

    ia_ceremonias = [{"equipo": "BD_X_G1", "autor": "ana", "n": 2}]


def test_familias_de_ia_por_estudiante():
    fam = sitio.familias_ia(DatosFalsos())
    assert fam["beto"]["masiva"] and fam["beto"]["ritmo"] and fam["ana"]["estilo"]


def test_paginas_de_reporte_por_audiencia():
    d = DatosFalsos()
    prof = reportes.pagina_equipo(d, "../../", "BD_X_G1", "profesor")
    est = reportes.pagina_equipo(d, "../../", "BD_X_G1", "estudiantes")
    assert "Factor sugerido" in prof and "Preguntas para la sustentación" in prof and "Completo" in prof
    assert "Factor sugerido" not in est and "sustentación</h2>" not in est and "Uso de IA" not in est
    assert "del 01/08/2026 al 04/09/2026" in est
    assert reportes.pagina_equipo(d, "", "otro", "profesor") is None
    e = reportes.pagina_estudiante(d, "../../", "beto", "estudiantes")
    assert "Qué puede mejorar" in e and "regular" in e and "factor" not in e.lower()
    assert "Preguntas para la sustentación" in reportes.pagina_estudiante(d, "", "beto", "profesor")
    assert "Por equipo" in reportes.pagina_indice(d, "", {"curso": "Bases de Datos", "periodo": "2630"})


def test_pdfs_se_generan():
    d = DatosFalsos()
    for pdf in (reportes.pdf_equipo(d, "BD_X_G1", "profesor"), reportes.pdf_equipo(d, "BD_X_G1", "estudiantes"),
                reportes.pdf_estudiante(d, "beto", "estudiantes"), reportes.pdf_estudiante(d, "ana", "profesor"),
                reportes.pdf_curso(d, {"curso": "Bases de Datos", "periodo": "2630"})):
        assert pdf.startswith(b"%PDF") and len(pdf) > 1500
    assert reportes.pdf_equipo(d, "otro", "profesor") is None


def test_texto_seguro_para_pdf():
    assert reportes._t("a ≥ b → c — <x> & 🤖") == "a &gt;= b -&gt; c - &lt;x&gt; &amp; "


def test_recomendaciones():
    assert any("regular" in x for x in reportes.recomendaciones({"semanas_activas": 1, "semanas_equipo": 4, "commits": 3}))
    assert reportes.recomendaciones({"semanas_activas": 4, "semanas_equipo": 4, "commits": 9, "issues_cerradas": 2, "prs": 1,
                                     "revisiones": 2, "indice_aporte": 1.0})[0].startswith("Mantener")


class _CursorVacio:
    """Cursor de una asignatura que todavía no tiene revisiones."""

    description = []

    def execute(self, *a):
        pass

    def fetchall(self):
        return []


def test_asignatura_sin_revisiones_tiene_todas_las_vistas():
    d = sitio.Datos(_CursorVacio(), "bd")
    assert d.vacio and d.revisada == {} and d.uso_ia == [] and d.ent_actual is None
    assert sitio.familias_ia(d) == {}
