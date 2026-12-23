"""Reportes consolidados: curso, equipo y estudiante, en página web y en PDF.

Dos audiencias:
- profesor: todo (pre-nota, justificación, factor sugerido, señales, uso de IA, preguntas de sustentación);
- estudiantes: lo formativo (nivel por criterio, qué se cumple y qué falta, preguntas guía y su actividad),
  sin factor individual, sin señales ni preguntas de sustentación.

Los datos salen de `sitio.Datos` (la revisión más reciente de cada equipo y entrega). El PDF se arma con
reportlab, que no necesita dependencias del sistema.
"""
from __future__ import annotations

import datetime as dt
import io
from collections import defaultdict

from . import marca
from .report import PREGUNTAS
from .sitio import (TITULOS_CHECK, Datos, E, _barras_h, _chip_nota, _hero, _kpis, _tabla, barra_equipo, corto, familias_ia, seg)

AUDIENCIAS = {"profesor": "Profesor", "estudiantes": "Estudiantes"}
ID_DE_TITULO = {v: k for k, v in TITULOS_CHECK.items()}
ID_DE_TITULO.update({"README según la plantilla": "readme", "Integración de mensajería (evidencia)": "sms"})


# ====================================================================== datos consolidados

def recomendaciones(a: dict) -> list[str]:
    """Qué puede mejorar un estudiante, a partir de su actividad (sin juicios sobre la nota)."""
    salida = []
    semanas, total = int(a.get("semanas_activas") or 0), int(a.get("semanas_equipo") or 0)
    if total and semanas / total < 0.5:
        salida.append(f"Trabajar de forma más regular: tuvo actividad en {semanas} de {total} semanas del equipo.")
    if not int(a.get("commits") or 0):
        salida.append("Subir su trabajo al repositorio con commits propios: hoy no aparecen commits suyos.")
    if not int(a.get("issues_cerradas") or 0):
        salida.append("Asignarse historias o tareas en el tablero y cerrarlas al terminarlas.")
    if not int(a.get("prs") or 0):
        salida.append("Integrar su trabajo con pull requests en lugar de subirlo directo a la rama principal.")
    if not int(a.get("revisiones") or 0):
        salida.append("Revisar los pull requests de sus compañeros: es parte del trabajo en equipo y del aprendizaje.")
    if float(a.get("indice_aporte") or 0) < 0.5 and int(a.get("commits") or 0):
        salida.append("Aumentar su parte del trabajo: su aporte está por debajo de lo que le corresponde en un reparto parejo.")
    return salida or ["Mantener el ritmo: su actividad es regular y visible en el repositorio."]


def equipo(d: Datos, eq: str) -> dict | None:
    if eq not in d.rev_eq:
        return None
    entregas = []
    for f in d.rev_eq[eq]:
        ent = f["entrega"]
        fallas = d.fal_eq.get((eq, ent), [])
        por_check = defaultdict(list)
        for x in fallas:
            por_check[x["verificacion"]].append(x["indicador"])
        guia = [PREGUNTAS[ID_DE_TITULO[v]] for v in por_check if ID_DE_TITULO.get(v) in PREGUNTAS]
        entregas.append({"entrega": ent, "nombre": f["entrega_nombre"], "hasta": f["hasta"], "desde": f.get("desde"),
                         "pre_nota": f["pre_nota"], "peso": f["peso_cubierto"], "criterios": d.crit_eq.get((eq, ent), []),
                         "fallas": dict(por_check), "guia": guia})
    ultima = d.rev_eq[eq][-1]["entrega"]
    miembros = [a for a in d.ap_eq.get(eq, []) if a["entrega"] == ultima]
    fam = familias_ia(d)
    preguntas = defaultdict(list)
    for a in miembros:
        for p in d.preg_lg.get(a["login"], []):
            if p["entrega"] == ultima:
                preguntas[a["login"]].append(p["pregunta"])
    return {"equipo": eq, "repo": d.repo_de.get(eq, ""), "entregas": entregas, "miembros": miembros,
            "ia": {a["login"]: fam.get(a["login"], {}) for a in miembros},
            "ia_equipo": [x for x in d.ia_eq.get(eq, []) if x["login"] == "(equipo)"],
            "senales": d.sen_eq.get(eq, []), "preguntas": dict(preguntas), "agil": d.agil.get(eq),
            "sonar": d.sonar_int.get(eq) or d.sonar_eq.get(eq), "actividad": d.actividad.get(eq, {}),
            "revisada": d.revisada.get(eq)}


def estudiante(d: Datos, login: str) -> dict | None:
    if login not in d.equipo_de:
        return None
    eq = d.equipo_de[login]
    rec = d.rec_lg.get(login, [])
    # Último registro de cada entrega (el récord trae una fila por día de revisión).
    por_entrega = {}
    for x in rec:
        por_entrega[x["entrega"]] = x
    ultimo = rec[-1] if rec else {}
    return {"login": login, "equipo": eq, "repo": d.repo_de.get(eq, ""), "entregas": list(por_entrega.values()),
            "ultimo": ultimo, "ia": familias_ia(d).get(login, {}), "senales": d.sen_lg.get(login, []),
            "preguntas": d.preg_lg.get(login, []), "recomendaciones": recomendaciones(ultimo) if ultimo else [],
            "nombre_entrega": d.nombre_entrega,
            "nota_equipo": {f["entrega"]: f["pre_nota"] for f in d.rev_eq.get(eq, [])}}


# ====================================================================== páginas

def _acciones(r: str, base: str, para: str) -> str:
    """Botones de audiencia y descarga. `base` = ruta del reporte sin extensión, relativa a la raíz."""
    tabs = seg([(f"{r}{base}?para={k}", f"Para {n.lower()}", k == para, "") for k, n in AUDIENCIAS.items()], "Versión del reporte")
    return (f'<div class="rep-acc"><span class="et">Versión</span>{tabs}'
            f'<a class="btn peq sec" href="{r}{base}.pdf?para={para}">⬇ PDF para {AUDIENCIAS[para].lower()}</a></div>')


def _ventana(e: dict) -> str:
    desde = e.get("desde")
    return f"del {desde:%d/%m/%Y} al {e['hasta']:%d/%m/%Y}" if desde else f"hasta el {e['hasta']:%d/%m/%Y}"


def pagina_indice(d: Datos, r: str, cfg: dict) -> str:
    if d.vacio:
        return (_hero("Reportes", "Reportes consolidados")
                + f'<div class="vacio">Aún no hay revisiones de esta asignatura. <a href="{r}revisiones">Lance una revisión</a>.</div>')
    filas = []
    for eq in sorted(d.rev_eq):
        ult = d.rev_eq[eq][-1]
        n = sum(1 for a in d.ap_eq.get(eq, []) if a["entrega"] == ult["entrega"])
        filas.append([f'<a href="{r}reportes/equipo/{E(eq)}?para=profesor"><b>{E(eq)}</b></a>', E(ult["entrega_nombre"]), _chip_nota(ult["pre_nota"]), str(n),
                      f'<a class="btn peq sec" href="{r}reportes/equipo/{E(eq)}?para=profesor">Profesor</a> '
                      f'<a class="btn peq sec" href="{r}reportes/equipo/{E(eq)}?para=estudiantes">Estudiantes</a> '
                      f'<a class="btn peq sec" href="{r}reportes/equipo/{E(eq)}.pdf?para=estudiantes">⬇ PDF estudiantes</a>'])
    est = []
    for login, eq in sorted(d.equipo_de.items(), key=lambda kv: (kv[1], kv[0].lower())):
        est.append([f'<a href="{r}reportes/estudiante/{E(login)}?para=estudiantes">{E(login)}</a>', E(corto(eq)),
                    f'<a class="btn peq sec" href="{r}reportes/estudiante/{E(login)}?para=estudiantes">Ver</a> '
                    f'<a class="btn peq sec" href="{r}reportes/estudiante/{E(login)}.pdf?para=estudiantes">⬇ PDF</a>'])
    return (_hero(f"{E(cfg.get('curso', ''))} · período {E(str(cfg.get('periodo', '')))}", "Reportes consolidados",
                  "Cada reporte se ve aquí y se descarga en PDF. La versión <b>para estudiantes</b> es formativa (sin factor individual, "
                  "señales ni preguntas de sustentación); la versión <b>para el profesor</b> trae todo.",
                  f'<a class="btn" href="{r}reportes/curso.pdf">PDF del curso (profesor)</a>')
            + _kpis([(str(len(d.rev_eq)), "equipos"), (str(len(d.equipo_de)), "estudiantes"),
                     (str(len(d.entregas)), "entregas revisadas")])
            + "<h2>Por equipo</h2>" + _tabla(["Equipo", "Última entrega", "Pre-nota", "Integrantes", "Reporte"], filas)
            + "<h2>Por estudiante</h2>" + _tabla(["Estudiante", "Equipo", "Reporte"], est))


def _criterios_html(e: dict, para: str) -> str:
    filas = []
    for c in e["criterios"]:
        puntaje = _chip_nota(c["puntaje"]) if c["puntaje"] is not None else '<span class="mut">profesor</span>'
        fila = [E(c["criterio"]), f'{float(c["peso"]) * 100:.0f}%', E(c["nivel"] or "—"), puntaje]
        if para == "profesor":
            fila.append(E(c.get("justificacion_ia") or ""))
        filas.append(fila)
    enc = ["Criterio", "Peso", "Nivel", "Puntaje sugerido"] + (["Justificación (IA)"] if para == "profesor" else [])
    return _tabla(enc, filas)


def pagina_equipo(d: Datos, r: str, eq: str, para: str) -> str | None:
    x = equipo(d, eq)
    if x is None:
        return None
    prof = para == "profesor"
    partes = [barra_equipo(r, eq, sorted(d.rev_eq), "reporte", x["repo"]),
              _hero(f"Reporte para {AUDIENCIAS[para].lower()}", E(eq),
                    f"Repositorio {E(x['repo'])}" + (f" · revisado el {x['revisada']:%d/%m/%Y %H:%M}" if x["revisada"] else ""),
                    _acciones(r, f"reportes/equipo/{eq}", para))]
    if not prof:
        partes.append('<div class="aviso">Reporte formativo: muestra lo que se ve en el repositorio frente a la rúbrica. Los puntajes son '
                      '<b>sugeridos</b>; la nota la define el profesor después de la sustentación.</div>')
    for e in x["entregas"]:
        grafica = _barras_h([(c["criterio"], c["puntaje"], "") for c in e["criterios"] if c["puntaje"] is not None])
        fallas = "".join(f"<li><b>{E(k)}:</b> " + "; ".join(E(i) for i in v[:4]) + "</li>" for k, v in e["fallas"].items())
        guia = "".join(f"<li>{E(p)}</li>" for p in e["guia"])
        partes.append(
            f'<h2>{E(e["nombre"])} <span class="mut" style="font-weight:400;font-size:14px">período evaluado {_ventana(e)}</span> '
            f'{_chip_nota(e["pre_nota"])}</h2><div class="g2"><div class="card">{grafica}</div>'
            f'<div class="card"><h3>Qué falta</h3><ul class="lst">{fallas or "<li>Se cumplen todos los indicadores medibles.</li>"}</ul>'
            + (f'<h3 style="margin-top:10px">Preguntas guía</h3><ul class="lst">{guia}</ul>' if guia else "") + "</div></div>"
            + _criterios_html(e, para))
    cols = ["Estudiante", "Commits", "Semanas activas", "Issues cerradas", "PRs", "Revisiones"] + (["Factor sugerido"] if prof else [])
    filas = []
    for a in x["miembros"]:
        fila = [f'<a href="{r}reportes/estudiante/{E(a["login"])}?para={para}">{E(a["login"])}</a>', a["commits"],
                f'{a["semanas_activas"]}/{a["semanas_equipo"]}', a["issues_cerradas"], a["prs"], a["revisiones"]]
        if prof:
            fila.append(f'<b>{a["factor_sugerido"]}</b>')
        filas.append(fila)
    partes.append("<h2>Integrantes</h2>" + _tabla(cols, filas, {1, 3, 4, 5, 6}))
    if prof:
        from .checks import FAMILIAS_IA

        ia = [[E(login)] + [str(len(fams.get(k, []))) if fams.get(k) else "—" for k in FAMILIAS_IA] for login, fams in x["ia"].items()]
        partes.append("<h2>Uso de IA por estudiante</h2>" + _tabla(["Estudiante"] + [n for n, _ in FAMILIAS_IA.values()], ia)
                      + (("<ul class='lst'>" + "".join(f"<li>{E(i['detalle'])}</li>" for i in x["ia_equipo"]) + "</ul>") if x["ia_equipo"] else ""))
        sen = "".join(f"<li><b>{E(s['login'])}</b>: {E(s['detalle'])}</li>" for s in {(s['login'], s['detalle']): s for s in x["senales"]}.values())
        partes.append(f"<h2>Señales de proceso</h2><ul class='lst'>{sen or '<li>Ninguna.</li>'}</ul>")
        pq = "".join(f"<h3>{E(login)}</h3><ol>" + "".join(f"<li>{E(p)}</li>" for p in ps) + "</ol>" for login, ps in x["preguntas"].items())
        partes.append(f'<h2>Preguntas para la sustentación</h2><div class="card">{pq or "<p class=mut>Sin preguntas generadas.</p>"}</div>')
    return "".join(partes)


def pagina_estudiante(d: Datos, r: str, login: str, para: str) -> str | None:
    x = estudiante(d, login)
    if x is None:
        return None
    prof = para == "profesor"
    u = x["ultimo"]
    filas = [[E(e["entrega_nombre"]), f'{e["hasta"]:%d/%m/%Y}', e["commits"], f'{e["semanas_activas"]}/{e["semanas_equipo"]}',
              e["issues_cerradas"], e["prs"], e["revisiones"], _chip_nota(x["nota_equipo"].get(e["entrega"]))]
             + ([f'<b>{e["factor_sugerido"]}</b>'] if prof else []) for e in x["entregas"]]
    cols = ["Entrega", "Corte", "Commits", "Semanas", "Issues cerradas", "PRs", "Revisiones", "Pre-nota del equipo"] + (["Factor"] if prof else [])
    partes = [_hero(f'Reporte para {AUDIENCIAS[para].lower()} · equipo <a href="{r}reportes/equipo/{E(x["equipo"])}?para={para}">{E(x["equipo"])}</a>',
                    E(login), "", _acciones(r, f"reportes/estudiante/{login}", para)),
              _kpis([(str(u.get("commits", 0)), "commits"), (f'{u.get("semanas_activas", 0)}/{u.get("semanas_equipo", 0)}', "semanas activas"),
                     (str(u.get("issues_cerradas", 0)), "issues cerradas"), (str(u.get("prs", 0)), "PR"), (str(u.get("revisiones", 0)), "revisiones de PR")]
                    + ([(str(u.get("factor_sugerido", "—")), "factor sugerido")] if prof else [])),
              "<h2>Cómo va, entrega a entrega</h2>" + _tabla(cols, filas, {2, 4, 5, 6}),
              "<h2>Qué puede mejorar</h2><ul class='lst'>" + "".join(f"<li>{E(t)}</li>" for t in x["recomendaciones"]) + "</ul>"]
    if prof:
        from .checks import FAMILIAS_IA

        ia = "".join(f"<li><b>{E(FAMILIAS_IA[k][0])}:</b> " + "; ".join(E(i["detalle"]) for i in v) + "</li>" for k, v in x["ia"].items() if v)
        partes.append(f"<h2>Uso de IA</h2><ul class='lst'>{ia or '<li>Sin evidencia directa ni indicios.</li>'}</ul>")
        sen = "".join(f"<li>{E(s['detalle'])}</li>" for s in {s['detalle']: s for s in x["senales"]}.values())
        partes.append(f"<h2>Señales de proceso</h2><ul class='lst'>{sen or '<li>Ninguna.</li>'}</ul>")
        pq = "".join(f"<li>{E(p['pregunta'])}</li>" for p in x["preguntas"])
        partes.append(f'<h2>Preguntas para la sustentación</h2><div class="card"><ol>{pq}</ol></div>' if pq else "")
    return "".join(partes)


# ====================================================================== PDF

_REEMPLAZOS = {"≥": ">=", "≤": "<=", "→": "->", "←": "<-", "✅": "[ok]", "❌": "[x]", "🔴": "", "🟡": "", "ℹ️": "", "·": "-",
               "–": "-", "—": "-", "“": '"', "”": '"', "‘": "'", "’": "'", "…": "...", "•": "-"}


def _t(texto) -> str:
    """Texto seguro para las fuentes base del PDF (Latin-1) y escapado para los párrafos de reportlab."""
    s = "" if texto is None else str(texto)
    for a, b in _REEMPLAZOS.items():
        s = s.replace(a, b)
    s = s.encode("latin-1", "ignore").decode("latin-1")
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class _PDF:
    """Constructor mínimo de reportes en PDF con la identidad del portal."""

    def __init__(self, titulo: str, subtitulo: str):
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import letter
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import cm

        self.colors, self.cm = colors, cm
        self.azul, self.oro = colors.HexColor("#2c5697"), colors.HexColor("#f2b705")
        base = getSampleStyleSheet()
        self.st = {
            "h1": ParagraphStyle("h1", parent=base["Title"], fontName="Helvetica-Bold", fontSize=18, textColor=self.azul, alignment=0, spaceAfter=2),
            "sub": ParagraphStyle("sub", parent=base["Normal"], fontSize=9.5, textColor=colors.HexColor("#5b6679"), spaceAfter=8),
            "h2": ParagraphStyle("h2", parent=base["Heading2"], fontName="Helvetica-Bold", fontSize=12.5, textColor=self.azul, spaceBefore=10, spaceAfter=4),
            "h3": ParagraphStyle("h3", parent=base["Heading3"], fontName="Helvetica-Bold", fontSize=10.5, spaceBefore=6, spaceAfter=2),
            "p": ParagraphStyle("p", parent=base["Normal"], fontSize=9, leading=12),
            "c": ParagraphStyle("c", parent=base["Normal"], fontSize=8, leading=10),
            "aviso": ParagraphStyle("aviso", parent=base["Normal"], fontSize=8.5, leading=11, backColor=colors.HexColor("#fff4cc"),
                                    borderColor=self.oro, borderWidth=0.6, borderPadding=6, spaceBefore=4, spaceAfter=8),
        }
        self.titulo, self.subtitulo = titulo, subtitulo
        self.historia = []
        self.ancho = letter[0] - 3.2 * cm
        self.pagesize = letter

    def p(self, texto: str, estilo: str = "p"):
        from reportlab.platypus import Paragraph

        self.historia.append(Paragraph(texto, self.st[estilo]))

    def h(self, texto: str, nivel: int = 2):
        self.p(_t(texto), f"h{nivel}")

    def lista(self, items: list[str]):
        for x in items:
            self.p("- " + _t(x))

    def tabla(self, encabezado: list[str], filas: list[list], anchos: list[float] | None = None, notas: dict | None = None):
        """`notas`: {columna: True} para colorear la celda según el puntaje (0 a 5)."""
        from reportlab.platypus import Paragraph, Table, TableStyle

        if not filas:
            self.p("<i>Sin datos.</i>")
            return
        c = self.colors
        datos = [[Paragraph(f"<b>{_t(x)}</b>", self.st["c"]) for x in encabezado]]
        estilos = [("BACKGROUND", (0, 0), (-1, 0), c.HexColor("#e8ecf2")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                   ("GRID", (0, 0), (-1, -1), 0.3, c.HexColor("#dfe4ec")), ("TOPPADDING", (0, 0), (-1, -1), 3),
                   ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
        for i, fila in enumerate(filas, 1):
            datos.append([Paragraph(_t(x), self.st["c"]) for x in fila])
            for col in (notas or {}):
                try:
                    v = float(fila[col])
                except (TypeError, ValueError):
                    continue
                color = "#e2f4ea" if v >= 4 else "#fdf1d3" if v >= 3 else "#fbe4e2"
                estilos.append(("BACKGROUND", (col, i), (col, i), c.HexColor(color)))
        if anchos:
            total = sum(anchos)
            anchos = [self.ancho * a / total for a in anchos]
        t = Table(datos, colWidths=anchos, repeatRows=1)
        t.setStyle(TableStyle(estilos))
        self.historia.append(t)

    def barras(self, items: list[tuple[str, float]]):
        """Barras horizontales de puntaje (0 a 5)."""
        from reportlab.graphics.shapes import Drawing, Rect, String

        items = [(n, float(v)) for n, v in items if v is not None]
        if not items:
            return
        fila, izq = 15, 190
        util = self.ancho - izq - 40
        dib = Drawing(self.ancho, fila * len(items) + 6)
        for i, (n, v) in enumerate(reversed(items)):
            y = i * fila + 3
            color = self.colors.HexColor("#17794a" if v >= 4 else "#e0a100" if v >= 3 else "#b3261e")
            dib.add(String(izq - 6, y + 3, _t(n if len(n) <= 42 else n[:41] + "...").replace("&amp;", "&"), fontSize=7.5, textAnchor="end"))
            dib.add(Rect(izq, y, util, 10, fillColor=self.colors.HexColor("#e8ecf2"), strokeColor=None))
            dib.add(Rect(izq, y, util * v / 5, 10, fillColor=color, strokeColor=None))
            dib.add(String(izq + util * v / 5 + 4, y + 2, f"{v:.1f}", fontSize=7.5))
        self.historia.append(dib)

    def salto(self):
        from reportlab.platypus import PageBreak

        self.historia.append(PageBreak())

    def construir(self) -> bytes:
        from reportlab.platypus import SimpleDocTemplate

        buf = io.BytesIO()
        cm = self.cm
        titulo, azul, oro = self.titulo, self.azul, self.oro

        def pie(canvas, doc):
            canvas.saveState()
            canvas.setFillColor(azul)
            canvas.rect(0, self.pagesize[1] - 0.9 * cm, self.pagesize[0], 0.9 * cm, stroke=0, fill=1)
            canvas.setFillColor(oro)
            canvas.rect(0, self.pagesize[1] - 0.98 * cm, self.pagesize[0], 0.08 * cm, stroke=0, fill=1)
            canvas.setFillColor(self.colors.white)
            canvas.setFont("Helvetica-Bold", 9)
            canvas.drawString(1.6 * cm, self.pagesize[1] - 0.6 * cm, _t(marca.UNIVERSIDAD).replace("&amp;", "&"))
            canvas.setFont("Helvetica", 8)
            canvas.drawRightString(self.pagesize[0] - 1.6 * cm, self.pagesize[1] - 0.6 * cm, _t(titulo).replace("&amp;", "&")[:90])
            canvas.setFillColor(self.colors.HexColor("#5b6679"))
            canvas.drawString(1.6 * cm, 0.9 * cm, _t(f"{marca.PRODUCTO} - generado el {dt.datetime.now():%d/%m/%Y %H:%M}. "
                                                    "Los puntajes son sugerencias: la nota la decide el profesor.").replace("&amp;", "&"))
            canvas.drawRightString(self.pagesize[0] - 1.6 * cm, 0.9 * cm, f"Página {doc.page}")
            canvas.restoreState()

        doc = SimpleDocTemplate(buf, pagesize=self.pagesize, leftMargin=1.6 * cm, rightMargin=1.6 * cm, topMargin=1.6 * cm,
                                bottomMargin=1.6 * cm, title=self.titulo, author=marca.PRODUCTO)
        doc.build(self.historia, onFirstPage=pie, onLaterPages=pie)
        return buf.getvalue()


def _pdf_equipo(pdf: _PDF, x: dict, para: str, cabecera: bool = True) -> None:
    prof = para == "profesor"
    if cabecera:
        pdf.p(_t(x["equipo"]), "h1")
        pdf.p(_t(f"Repositorio {x['repo']} - reporte para {AUDIENCIAS[para].lower()}"
                 + (f" - revisado el {x['revisada']:%d/%m/%Y %H:%M}" if x["revisada"] else "")), "sub")
    else:
        pdf.h(f"{x['equipo']}", 2)
    if not prof and cabecera:
        pdf.p(_t("Reporte formativo: muestra lo que se ve en el repositorio frente a la rúbrica. Los puntajes son sugeridos; "
                 "la nota la define el profesor después de la sustentación."), "aviso")
    for e in x["entregas"]:
        nota = f" - pre-nota sugerida {float(e['pre_nota']):.2f}" if e["pre_nota"] is not None else ""
        pdf.h(f"{e['nombre']}{nota}", 3 if not cabecera else 2)
        pdf.p(_t(f"Período evaluado {_ventana(e)}. Cubre el {float(e['peso'] or 0) * 100:.0f}% del peso de la rúbrica."), "sub")
        pdf.barras([(c["criterio"], c["puntaje"]) for c in e["criterios"] if c["puntaje"] is not None])
        filas = [[c["criterio"], f'{float(c["peso"]) * 100:.0f}%', c["nivel"] or "-",
                  f'{float(c["puntaje"]):.1f}' if c["puntaje"] is not None else "profesor"]
                 + ([c.get("justificacion_ia") or ""] if prof else []) for c in e["criterios"]]
        pdf.tabla(["Criterio", "Peso", "Nivel", "Puntaje"] + (["Justificación (IA)"] if prof else []), filas,
                  [4, 1, 1.6, 1.3] + ([7] if prof else []), {3: True})
        if e["fallas"]:
            pdf.h("Qué falta", 3)
            pdf.lista([f"{k}: " + "; ".join(v[:3]) for k, v in e["fallas"].items()])
        if e["guia"] and not prof:
            pdf.h("Preguntas guía para el equipo", 3)
            pdf.lista(e["guia"])
    pdf.h("Integrantes", 3 if not cabecera else 2)
    pdf.tabla(["Estudiante", "Commits", "Semanas", "Issues cerradas", "PRs", "Revisiones"] + (["Factor"] if prof else []),
              [[a["login"], a["commits"], f'{a["semanas_activas"]}/{a["semanas_equipo"]}', a["issues_cerradas"], a["prs"], a["revisiones"]]
               + ([a["factor_sugerido"]] if prof else []) for a in x["miembros"]])
    if prof:
        from .checks import FAMILIAS_IA

        pdf.h("Uso de IA por estudiante (hallazgos por tipo)", 3)
        pdf.tabla(["Estudiante"] + [n for n, _ in FAMILIAS_IA.values()],
                  [[login] + [len(f.get(k, [])) or "-" for k in FAMILIAS_IA] for login, f in x["ia"].items()])
        sen = list({(s["login"], s["detalle"]): s for s in x["senales"]}.values())
        if sen:
            pdf.h("Señales de proceso", 3)
            pdf.lista([f"{s['login']}: {s['detalle']}" for s in sen])
        if x["preguntas"] and cabecera:
            pdf.h("Preguntas para la sustentación", 2)
            for login, ps in x["preguntas"].items():
                pdf.p(f"<b>{_t(login)}</b>")
                pdf.lista(ps)


def pdf_equipo(d: Datos, eq: str, para: str) -> bytes | None:
    x = equipo(d, eq)
    if x is None:
        return None
    pdf = _PDF(f"Reporte del equipo {eq}", "")
    _pdf_equipo(pdf, x, para)
    return pdf.construir()


def pdf_estudiante(d: Datos, login: str, para: str) -> bytes | None:
    x = estudiante(d, login)
    if x is None:
        return None
    prof = para == "profesor"
    pdf = _PDF(f"Reporte de {login}", "")
    pdf.p(_t(login), "h1")
    pdf.p(_t(f"Equipo {x['equipo']} - reporte para {AUDIENCIAS[para].lower()}"), "sub")
    pdf.h("Cómo va, entrega a entrega")
    pdf.tabla(["Entrega", "Corte", "Commits", "Semanas", "Issues cerradas", "PRs", "Revisiones", "Pre-nota del equipo"] + (["Factor"] if prof else []),
              [[e["entrega_nombre"], f'{e["hasta"]:%d/%m/%Y}', e["commits"], f'{e["semanas_activas"]}/{e["semanas_equipo"]}', e["issues_cerradas"],
                e["prs"], e["revisiones"], f'{float(x["nota_equipo"][e["entrega"]]):.2f}' if x["nota_equipo"].get(e["entrega"]) is not None else "-"]
               + ([e["factor_sugerido"]] if prof else []) for e in x["entregas"]], notas={7: True})
    pdf.h("Qué puede mejorar")
    pdf.lista(x["recomendaciones"])
    if prof:
        from .checks import FAMILIAS_IA

        pdf.h("Uso de IA")
        pdf.lista([f"{FAMILIAS_IA[k][0]}: {i['detalle']}" for k, v in x["ia"].items() for i in v] or ["Sin evidencia directa ni indicios."])
        sen = list({s["detalle"]: s for s in x["senales"]}.values())
        if sen:
            pdf.h("Señales de proceso")
            pdf.lista([s["detalle"] for s in sen])
        if x["preguntas"]:
            pdf.h("Preguntas para la sustentación")
            pdf.lista([p["pregunta"] for p in x["preguntas"]])
    return pdf.construir()


def pdf_curso(d: Datos, cfg: dict) -> bytes:
    """Consolidado para el profesor: resumen del curso y una sección por equipo con sus estudiantes."""
    from .checks import FAMILIAS_IA

    pdf = _PDF(f"Reporte del curso {cfg.get('curso', '')}", "")
    pdf.p(_t(cfg.get("curso", "Curso")), "h1")
    pdf.p(_t(f"Período {cfg.get('periodo', '')} - {len(d.rev_eq)} equipos, {len(d.equipo_de)} estudiantes - reporte para el profesor"), "sub")
    if d.vacio:
        pdf.p("Aún no hay revisiones de esta asignatura.")
        return pdf.construir()
    entregas = [e for e, _ in d.entregas]
    nombres = dict(d.entregas)
    pdf.h("Pre-nota sugerida por equipo y entrega")
    pdf.tabla(["Equipo"] + [nombres[e] for e in entregas],
              [[eq] + [next((f"{float(f['pre_nota']):.2f}" for f in filas if f["entrega"] == e and f["pre_nota"] is not None), "-") for e in entregas]
               for eq, filas in sorted(d.rev_eq.items())], notas={i + 1: True for i in range(len(entregas))})
    fam = familias_ia(d)
    pdf.h("Uso de IA: estudiantes con hallazgos, por equipo")
    pdf.tabla(["Equipo", "Estudiantes"] + [n for n, _ in FAMILIAS_IA.values()],
              [[eq, sum(1 for l, e in d.equipo_de.items() if e == eq)]
               + [sum(1 for l, e in d.equipo_de.items() if e == eq and fam.get(l, {}).get(k)) for k in FAMILIAS_IA]
               for eq in sorted(d.rev_eq)])
    pdf.p(_t("Evidencia directa: huella explícita de una herramienta. Subida masiva: código o archivos que llegan en bloque. "
             "Estilo: rasgos de texto generado. Ritmo: trabajo concentrado antes del corte. Solo la evidencia directa es un hecho; "
             "lo demás son indicios para la sustentación."), "aviso")
    for eq in sorted(d.rev_eq):
        pdf.salto()
        _pdf_equipo(pdf, equipo(d, eq), "profesor", cabecera=False)
    return pdf.construir()
