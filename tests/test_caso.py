"""El caso del simulador: lectura, validación, versiones y que ningún hecho llegue a los estudiantes."""
import copy
import io
import re
from pathlib import Path

import pytest

from reviewer import caso
from tests.test_grupos import Navegador, app, con_base, crear, sql  # noqa: F401

EJEMPLO = Path("config/caso_ejemplo.yaml").read_text(encoding="utf-8")


def ejemplo():
    c, errores = caso.leer(EJEMPLO)
    assert errores == []
    return c


def test_ejemplo_completo_y_de_ida_y_vuelta():
    c = ejemplo()
    assert caso.validar(c, 5) == []
    assert caso.leer(caso.escribir(c)) == (c, [])


def test_las_horas_sin_comillas_no_se_convierten_en_numeros():
    c, errores = caso.leer(EJEMPLO.replace('desde: "14:00", hasta: "17:00"', "desde: 14:00, hasta: 17:00"))
    assert not errores and c["clientes"][0]["horario"][1] == {"dia": "jueves", "desde": "14:00", "hasta": "17:00"}


@pytest.mark.parametrize("de, a, esperado", [
    ("tipo: regla ", "tipo: norma ", "«tipo» debe ser"),
    ("clientes: [C2]", "clientes: [C9]", "«C9» no existe"),
    ("id: S1-RN-02", "id: S1-RN-01", "repetido"),
    ("se_revela_si: preguntan por la hora", "se_revela: preguntan por la hora", "campo desconocido"),
    ("contradice: S1-RN-02", "contradice: S1-XX", "contradice a"),
    ("contradice: S1-RN-02", "contradice: S1-NF-03", "mismo cliente"),
    ("calidad: seguridad", "calidad: bonita", "«calidad» debe ser"),
    ('desde: "14:00"', 'desde: "18:00"', "posterior"),
    ('modulo: "02"', 'modulo: "09"', "no tiene el módulo"),
])
def test_errores_de_lectura(de, a, esperado):
    assert de in EJEMPLO
    assert any(esperado in e for e in caso.leer(EJEMPLO.replace(de, a, 1))[1])


@pytest.mark.parametrize("texto", ["", "hola", "- 1", "a: [", "a: &x [1]\nb: *x", "clientes: 3", "sistemas: [1, [2]]", "hechos: {a: 1}"])
def test_archivos_rotos_dan_error_y_no_fallan(texto):
    assert caso.leer(texto)[1]


def test_validador():
    def con(cambio):
        c = copy.deepcopy(ejemplo())
        cambio(c)
        return " ".join(x["texto"] for x in caso.validar(c))

    hecho = lambda c, i: next(h for h in c["hechos"] if h["id"] == i)
    assert "citas de 60 minutos" in " ".join(x["texto"] for x in caso.validar(ejemplo(), 6))
    assert "palabras del cliente" in con(lambda c: hecho(c, "S1-RN-01").update(lo_que_dice=""))
    assert "respuesta vaga" in con(lambda c: hecho(c, "S1-RN-01").update(respuesta_vaga=""))
    assert "respuesta vaga" not in con(lambda c: hecho(c, "S1-FU-01").update(respuesta_vaga=""))
    assert "contradicción" in con(lambda c: hecho(c, "S1-EX-01").update(contradice=""))
    assert "puede no elegir" in con(lambda c: hecho(c, "S1-FU-01").update(importancia="esencial"))
    assert "3 características" in con(lambda c: c["hechos"].remove(hecho(c, "S1-NF-04")))
    assert "medida" in con(lambda c: hecho(c, "S1-NF-03").update(referencia="Debe ser seguro."))
    assert "menos de dos clientes" in con(lambda c: hecho(c, "S1-EX-01").update(clientes=["C1"], contradice=""))
    assert "no tiene hechos esenciales" in con(lambda c: [h.update(importancia="deseable") for h in c["hechos"]])


def cargar(nav, texto=EJEMPLO):
    with nav.c.session_transaction() as s:
        csrf = s.get("csrf", "")
    return nav.c.post("/casos", data={"csrf": csrf, "archivo": (io.BytesIO(texto.encode()), "caso.yaml")}, content_type="multipart/form-data")


@con_base
def test_ciclo_del_caso(app):
    profe, clave = crear(app)
    assert cargar(profe, EJEMPLO.replace("[C2]", "[C9]")).status_code == 400
    assert sql("SELECT count(*) FROM sim.casos") == [(0,)]
    assert cargar(profe).headers["Location"] == "casos/1"
    for ruta in ("/casos", "/casos/1", "/casos/1/clientes/C1", "/casos/1/sistemas/S1", "/casos/1/hechos/S1-RN-01", "/casos/1/hechos/nuevo?sistema=S1", "/casos/ejemplo"):
        assert profe.get(ruta).status_code == 200, ruta
    assert profe.get("/casos/1/hechos/NO").status_code == 404
    # Un borrador no llega a los estudiantes ni a los grupos.
    ana = Navegador(app, "ana.perez", clave)
    assert "Bicicletas" not in ana.get("/mi-equipo").text and "cuaderno" not in ana.get("/mi-equipo").text
    # Editar: un cambio inválido no se guarda.
    datos = dict(id="S1-RN-01", modulo="01", clientes=["C1"], tipo="regla", se_revela_si="x", respuesta_vaga="Depende.", lo_que_dice="", referencia="Uno por persona", importancia="esencial")
    assert profe.post("/casos/1/hechos/S1-RN-01", **{**datos, "clientes": []}).status_code == 400
    assert profe.post("/casos/1/hechos/S1-RN-01", **datos).status_code == 302
    # Incompleto no se publica, aunque se envíe el formulario a mano.
    profe.post("/casos/1/publicar", confirmar="1")
    assert sql("SELECT estado FROM sim.casos") == [("borrador",)]
    profe.post("/casos/1/hechos/S1-RN-01", **{**datos, "lo_que_dice": "Uno y ya."})
    assert profe.post("/casos/1/clientes/C2", nombre="Óscar Peña", cargo="Jefe", personalidad="Cauto", duracion="60", horario="miércoles 08:00 - 13:00").status_code == 302
    assert profe.post("/casos/1/sistemas/S1", nombre="Préstamos", descripcion="Texto para el equipo", tipo_01="fijo", tipo_02="electivo").status_code == 302
    assert profe.post("/casos/1/hechos/nuevo", sistema="S1", **{**datos, "id": "S1-RN-09", "lo_que_dice": "Nueva"}).status_code == 302
    assert profe.post("/casos/1/hechos/S1-RN-09/eliminar").status_code == 302
    profe.post("/casos/1/publicar", confirmar="1")
    assert sql("SELECT estado, jsonb_array_length(contenido->'hechos') FROM sim.casos") == [("publicado", 8)]
    # Publicado: ya no se edita ni se borra.
    assert profe.post("/casos/1/hechos/S1-RN-01", **datos).status_code == 403
    assert profe.post("/casos/1/general", nombre="Otro").status_code == 403
    assert profe.post("/casos/1/eliminar", confirmar="1").status_code == 403
    # Se asigna a un grupo y otra versión lo reemplaza.
    profe.post("/grupos/1", repo="puj-course/FIS_2630_1204_G1", sistema="S1", activo="1")
    assert "Préstamos" in profe.get("/grupos").text
    assert profe.post("/casos/1/copiar").headers["Location"] == "../2"
    profe.post("/casos/2/publicar", confirmar="1")
    assert sql("SELECT version, estado FROM sim.casos ORDER BY id") == [(1, "archivado"), (2, "publicado")]
    # No se publica un caso que deje a un grupo sin su sistema.
    cargar(profe, re.sub(r"\bS1\b(?!-)", "S2", EJEMPLO))
    profe.post("/casos/3/publicar", confirmar="1")
    assert sql("SELECT estado FROM sim.casos WHERE id = 3") == [("borrador",)]


@con_base
def test_el_estudiante_no_ve_ningun_hecho(app):
    profe, clave = crear(app)
    cargar(profe)
    profe.post("/casos/1/publicar", confirmar="1")
    profe.post("/grupos/1", repo="puj-course/FIS_2630_1204_G1", sistema="S1", activo="1")
    ana = Navegador(app, "ana.perez", clave)
    pagina = ana.get("/mi-equipo").text
    c = ejemplo()
    assert "Préstamos" in pagina and "todo se anota en un cuaderno" in pagina and c["sistemas"][0]["descripcion"] in pagina
    secretos = [h[x] for h in c["hechos"] for x in ("id", "se_revela_si", "respuesta_vaga", "lo_que_dice", "referencia") if h[x]]
    secretos += [c["sistemas"][0]["prioridades"], *(v for x in c["sistemas"][0]["por_cliente"].values() for v in x.values())]
    assert not [s for s in secretos if s in pagina]
    for ruta in ("/casos", "/casos/1", "/casos/1/descargar", "/casos/1/sistemas/S1", "/casos/1/hechos/S1-RN-01", "/casos/1/hechos/nuevo?sistema=S1"):
        assert ana.get(ruta).status_code == 403, ruta


@con_base
def test_caso_de_un_periodo_anterior_se_reutiliza(app):
    profe, _ = crear(app)
    cargar(profe)
    profe.post("/casos/1/publicar", confirmar="1")
    profe.post("/periodos/nuevo", periodo="2710", prefijo="FIS_2710_", confirmar="1", fecha_entrega1="2027-03-05", fecha_entrega2="2027-04-16", fecha_entrega3="2027-05-21")
    assert "Usar en 2710" in profe.get("/casos").text
    profe.post("/casos/1/copiar")
    assert sql("SELECT periodo, version, estado FROM sim.casos ORDER BY id") == [("2630", 1, "publicado"), ("2710", 1, "borrador")]


@con_base
def test_un_monitor_ve_el_caso_pero_no_lo_cambia(app):
    profe, _ = crear(app)
    cargar(profe)
    profe.post("/admin/usuarios", login="monitor", nombre="Monitor", rol="colega")
    clave = re.search(r"<code>([^<]+)</code>", profe.get("/admin").text).group(1)
    mon = Navegador(app, "monitor", clave)
    assert mon.get("/casos/1/hechos/S1-RN-01").status_code == 200
    assert cargar(mon).status_code == 403
    for ruta in ("copiar", "general", "publicar", "eliminar", "clientes/C1", "sistemas/S1", "hechos/S1-RN-01", "hechos/S1-RN-01/eliminar"):
        assert mon.post(f"/casos/1/{ruta}").status_code == 403, ruta
