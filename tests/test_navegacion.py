"""Barra de navegación y selectores: cada pestaña lleva a su página y solo la elegida aparece activa."""
import re

from reviewer import reportes, sitio
from tests.test_reportes import DatosFalsos


def _activas(html):
    return re.findall(r'<a href="[^"]*" class=on aria-current=page>([^<]+)</a>', html)


def _href(html, texto):
    return re.search(rf'<nav[^>]*>.*?<a href="([^"]*)"[^>]*>{texto}</a>', html, re.S).group(1)


def test_panorama_siempre_navega_a_la_raiz():
    usuario = {"nombre": "P", "rol": "admin"}
    assert _href(sitio.pagina("x", "", "", "equipos", usuario), "Panorama") == "./"
    assert _href(sitio.pagina("x", "", "../../", "reportes", usuario), "Panorama") == "../../"
    assert _href(sitio.pagina("x", "", "", "equipos", usuario), "Equipos") == "equipos"


def test_solo_la_pestana_actual_queda_activa():
    usuario = {"nombre": "P", "rol": "admin"}
    for clave, nombre in [k for _, items in sitio.NAV for k in items]:
        assert _activas(sitio.pagina("x", "", "", clave, usuario)) == [nombre]
    # Páginas fuera de la barra (Mi cuenta, 404): ninguna pestaña activa, tampoco Panorama.
    assert _activas(sitio.pagina("x", "", "", "", usuario)) == []


def test_selector_de_asignatura_no_queda_vacio():
    asigs = [{"id": "fis", "nombre": "FIS"}, {"id": "bd", "nombre": "BD"}]
    html = sitio.pagina("x", "", "", "panorama", None, asignaturas=asigs, asignatura=asigs[1], ruta="")
    assert 'class="asig on" href="./?asignatura=bd"' in html


def test_version_del_reporte_marca_la_elegida():
    d = DatosFalsos()
    for para, otra in (("estudiantes", "profesor"), ("profesor", "estudiantes")):
        for html in (reportes.pagina_estudiante(d, "../../", "beto", para), reportes.pagina_equipo(d, "../../", "BD_X_G1", para)):
            elegidas = re.findall(r'<a href="[^"]*para=(\w+)" class=on', html)
            assert para in elegidas and otra not in elegidas, (para, elegidas)
            assert f"PDF para {para}" in html


def test_barra_de_equipo_marca_equipo_y_vista():
    html = sitio.barra_equipo("../", "FIS_G2", ["FIS_G1", "FIS_G2"], "agil")
    assert re.findall(r'class=on aria-current=true[^>]*>([^<]+)<', html) == ["G2", "Metodología ágil"]
