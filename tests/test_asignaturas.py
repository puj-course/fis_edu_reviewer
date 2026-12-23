"""Varias asignaturas, período y alcance de las rúbricas, verificaciones de Bases de Datos y criterios de IA."""
import datetime as dt

from reviewer import checks, configuracion, ia, trabajador
from tests.test_checks import CFG, commit, evidencia, issue


def test_semillas_incluyen_fis_y_bases_de_datos_con_rubricas_validas():
    sem = configuracion.semillas()
    assert list(sem)[0] == "fis" and "bd" in sem
    for aid, cfg in sem.items():
        assert configuracion.validar_curso(cfg) == [], aid
        for clave, r in cfg["_rubricas"].items():
            assert configuracion.validar_rubrica(r, clave) == [], (aid, clave)
            assert sum(float(c["peso"]) for c in r["criterios"]) <= 1.0001
    assert configuracion.cargar(None, asignatura="bd")["repo_prefijo"].startswith("BD_")


def test_validacion_de_la_seccion_evaluacion():
    assert configuracion.validar_evaluacion(None) == []
    assert configuracion.validar_evaluacion({"desde": "corte_anterior", "ramas": ["main"], "rutas": ["db"], "que_se_evalua": ["DDL"]}) == []
    errores = " ".join(configuracion.validar_evaluacion({"desde": "ayer", "ramas": "main", "otra": 1}))
    assert "fecha" in errores and "ramas" in errores and "otra" in errores


def test_ventana_de_evaluacion():
    cfg = {"entregas": {"e1": {"fecha": "2026-09-04"}, "e2": {"fecha": "2026-10-16"}},
           "_rubricas": {"e1": {}, "e2": {"evaluacion": {"desde": "corte_anterior"}}}}
    assert configuracion.ventana(cfg, "e1") == (None, "2026-09-04")
    assert configuracion.ventana(cfg, "e2") == ("2026-09-05", "2026-10-16")
    cfg["_rubricas"]["e1"] = {"evaluacion": {"desde": "2026-08-01"}}
    assert configuracion.ventana(cfg, "e1") == ("2026-08-01", "2026-09-04")
    cfg["_rubricas"]["e2"] = {}
    assert configuracion.ventana(cfg, "e2") == (None, "2026-10-16")  # sin `desde`: toda la historia


def test_la_ventana_filtra_la_actividad_pero_no_los_archivos():
    ev = evidencia(desde="2026-08-25")
    c = checks.Contexto(ev, CFG)
    assert {k["sha"][0] for k in c.commits} == {"b", "c"}  # a y d son del 20/08
    assert c.paths == ev["paths"]
    assert [p["numero"] for p in c.prs] == []  # el PR es del 20/08
    assert {i["numero"] for i in c.issues} == {1, 2}  # cerradas el 25/08: dentro de la ventana


def test_rutas_limitan_el_codigo_revisado():
    ev = evidencia(rutas=["db"], paths=["README.md", "src/App.java", "db/01_esquema.sql", "db/02_datos.sql"])
    c = checks.Contexto(ev, CFG)
    assert c.paths_alcance == ["db/01_esquema.sql", "db/02_datos.sql"]
    assert "0 archivos de código" in checks.codigo_fuente(c)["indicadores"][0]["texto"]


DDL = """-- esquema
CREATE TABLE cliente (id SERIAL PRIMARY KEY, nombre VARCHAR(80) NOT NULL, correo VARCHAR(120) UNIQUE);
CREATE TABLE producto (id SERIAL PRIMARY KEY, precio NUMERIC CHECK (precio > 0) NOT NULL);
CREATE TABLE pedido (id SERIAL PRIMARY KEY, cliente_id INT NOT NULL REFERENCES cliente(id), fecha DATE DEFAULT now());
CREATE INDEX pedido_cliente ON pedido (cliente_id);
""" + "\n".join(f"INSERT INTO cliente (nombre) VALUES ('c{i}');" for i in range(6))
CONSULTAS = """CREATE VIEW ventas AS SELECT c.nombre, count(*) FROM pedido p JOIN cliente c ON c.id = p.cliente_id GROUP BY c.nombre;
SELECT * FROM producto WHERE precio > (SELECT avg(precio) FROM producto);
CREATE OR REPLACE FUNCTION total() RETURNS int AS $$ SELECT 1 $$ LANGUAGE sql;
CREATE TRIGGER t AFTER INSERT ON pedido FOR EACH ROW EXECUTE FUNCTION total();
SELECT 1; SELECT 2; SELECT p.id FROM pedido p JOIN cliente c ON true JOIN producto x ON true GROUP BY p.id;"""


def ev_bd():
    paths = ["README.md", "docs/modelo-er.png", "docs/modelo_relacional.png", "docs/diccionario.md",
             "db/migrations/V1__esquema.sql", "db/migrations/V2__consultas.sql"]
    archivos = {"db/migrations/V1__esquema.sql": DDL, "db/migrations/V2__consultas.sql": CONSULTAS,
                "docs/diccionario.md": "# Diccionario de datos\nNormalización hasta 3FN.\nLlave primaria de cliente: id"}
    commits = [commit(x, "ana", m) for x, m in (("a", "feat(db): esquema inicial"), ("b", "feat(db): tabla pedido"),
                                               ("c", "fix(sql): restricciones"))]
    return evidencia(paths=paths, archivos=archivos, commits=commits, rutas=["db", "docs"])


def test_verificaciones_de_bases_de_datos():
    c = checks.Contexto(ev_bd(), CFG)
    modelo = checks.modelo_datos(c)
    assert modelo["nivel"] == "Excelente", modelo["indicadores"]
    ddl = checks.scripts_sql(c)
    assert ddl["nivel"] == "Excelente", ddl["indicadores"]
    assert "3 tabla(s)" in ddl["indicadores"][1]["texto"]
    consultas = checks.consultas_sql(c)
    assert consultas["razon"] == 1.0, consultas["indicadores"]
    mig = checks.migraciones(c)
    assert mig["razon"] == 1.0 and "Flyway" in mig["indicadores"][0]["texto"]
    vacio = checks.Contexto(evidencia(), CFG)
    assert checks.scripts_sql(vacio)["nivel"] == "Deficiente" and checks.modelo_datos(vacio)["nivel"] == "Deficiente"


def test_rubricas_de_bases_de_datos_se_evaluan():
    cfg = configuracion.semillas()["bd"]
    for clave, rub in cfg["_rubricas"].items():
        res = checks.evaluar(rub, ev_bd(), cfg)
        assert res["entrega"] == clave and len(res["criterios"]) == len(rub["criterios"])


def test_estilo_de_mensajes_de_commit():
    generado = ("feat: add comprehensive user management\n\n- **Models**: added User\n- **Views**: added list\n"
                "- **Tests**: added unit tests\n- **Docs**: updated readme")
    assert checks.estilo_mensaje(generado)
    assert checks.estilo_mensaje("✨ feat: nueva pantalla")
    assert not checks.estilo_mensaje("fix(lotes): valida la fecha de vencimiento (#12)")


def test_nuevos_criterios_de_ia():
    generado = "feat: x\n\n- **A**: uno\n- **B**: dos"
    commits = [commit(c, "ana", generado, fecha=f"2026-08-2{i}T10:00:00Z") for i, c in enumerate("abcd")]
    commits.append(dict(commit("e", "beto", "chore: subo el proyecto", fecha="2026-08-29T10:00:00Z"), archivos=120))
    estilo = ("Como usuario quiero registrar lotes — cabe destacar que es importante destacar la solución robusta e integral. "
              "En resumen, la propuesta garantiza y optimiza el proceso de manera eficiente. ✅ Listo. ") * 3
    issues = [dict(issue(n, f"HU {n}", estilo), autor="beto") for n in (1, 2)]
    tipos = {(e["login"], e["tipo"]) for e in checks.evidencias_ia(checks.Contexto(evidencia(commits=commits, issues=issues), CFG))}
    assert ("ana", "estilo_mensajes_commit") in tipos
    assert ("beto", "archivos_en_bloque") in tipos
    assert ("beto", "estilo_textos") in tipos
    assert all(t in checks.FAMILIA_DE for _, t in tipos)
    assert set(checks.FAMILIAS_IA) == {"directa", "masiva", "estilo", "ritmo"}


class _GH:
    token = "x"

    def __init__(self, archivos):
        self.archivos = archivos

    def get(self, ruta, opcional=False):
        return {"files": self.archivos}


def test_refinar_descarta_subidas_masivas_de_archivos_generados():
    e = {"login": "beto", "nivel": "indirecta", "tipo": "archivos_en_bloque", "detalle": "", "refs": ["eeeeeee"]}
    generados = [{"filename": f"node_modules/x{i}.js", "additions": 10} for i in range(80)]
    assert ia.refinar(_GH(generados), "o/r", [e]) == []
    propios = [{"filename": f"src/Clase{i}.java", "additions": 30} for i in range(30)]
    quedan = ia.refinar(_GH(propios), "o/r", [e])
    assert quedan and "30 archivos" in quedan[0]["detalle"]


def test_comando_del_trabajador_lleva_la_asignatura():
    cmd = trabajador.comando("todos", "auto", False, False, "bd")
    assert cmd[cmd.index("--asignatura") + 1] == "bd"


def test_fecha_de_hoy_no_rompe_la_ventana():
    hoy = dt.date.today().isoformat()
    cfg = {"entregas": {"e1": {"fecha": hoy}}, "_rubricas": {"e1": {"evaluacion": {"desde": "corte_anterior"}}}}
    assert configuracion.ventana(cfg, "e1") == (None, hoy)
