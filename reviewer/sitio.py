"""Páginas del portal del profesor, armadas en cada petición con los datos vivos de PostgreSQL.

Identidad de la Pontificia Universidad Javeriana y de Fundamentos de Ingeniería de Software.
Las rutas son limpias (`equipos/<equipo>`, `estudiantes/<login>`) y los enlaces relativos, así el
portal funciona igual en la raíz de un dominio o bajo una ruta de un proxy reverso.
"""
from __future__ import annotations

import datetime as dt
import html
from collections import defaultdict

from . import marca

ORG = "puj-course"
E = html.escape
SERIES = [f"var(--s{i})" for i in range(1, 7)]

CSS = marca.TOKENS + """
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.55 "Segoe UI",system-ui,-apple-system,Roboto,sans-serif}
a{color:var(--acc)}code{font-size:12px}
.barra{background:linear-gradient(120deg,var(--jav-azul-prof),var(--jav-azul-osc) 55%,var(--jav-azul));color:#fff;border-bottom:3px solid var(--jav-oro)}
.barra .in{max-width:1200px;margin:0 auto;padding:12px 16px 0;display:flex;flex-direction:column;gap:10px}
.marca{display:flex;align-items:center;gap:12px;color:#fff;text-decoration:none}
.marca .u{font-size:11px;letter-spacing:.12em;text-transform:uppercase;opacity:.8}
.marca .c{font-family:Georgia,"Times New Roman",serif;font-size:19px;font-weight:700;line-height:1.15}
.fila{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
.salir{color:#fff;opacity:.85;font:inherit;font-size:13px;background:none;cursor:pointer;border:1px solid rgba(255,255,255,.35);border-radius:999px;padding:4px 12px}
.quien a{color:#fff;font-size:13px;opacity:.9}.enlinea{display:inline;margin:0}
.salir:hover{opacity:1;background:rgba(255,255,255,.1)}
nav{display:flex;gap:2px;flex-wrap:nowrap;overflow-x:auto;scrollbar-width:thin;-webkit-overflow-scrolling:touch}
nav a{color:#dce6f7;text-decoration:none;font-weight:600;font-size:14px;padding:8px 12px;border-radius:8px 8px 0 0;white-space:nowrap}
nav a:hover{background:rgba(255,255,255,.08);color:#fff}nav a.on{background:var(--bg);color:var(--fg)}
main{max-width:1200px;margin:0 auto;padding:24px 16px 56px}
.hero{display:flex;justify-content:space-between;align-items:flex-end;gap:16px;flex-wrap:wrap;margin-bottom:18px}
.hero h1{font-family:Georgia,"Times New Roman",serif;font-size:28px;line-height:1.2;margin:0}
.kicker{color:var(--acc);font-size:12px;font-weight:700;letter-spacing:.12em;text-transform:uppercase;margin-bottom:4px}
h2{font-size:18px;margin:32px 0 12px;display:flex;align-items:center;gap:10px;flex-wrap:wrap}
h2::before{content:"";width:4px;height:18px;border-radius:2px;background:var(--jav-oro)}
h3{font-size:15px;margin:0 0 6px}.mut{color:var(--mut)}p{margin:0 0 10px}
.grid{display:grid;gap:14px;grid-template-columns:repeat(auto-fill,minmax(240px,1fr))}
.g2{display:grid;gap:14px;grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr))}
.card{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:16px;box-shadow:var(--sombra);min-width:0}
.card h3 a{text-decoration:none;color:var(--fg)}.card h3 a:hover{color:var(--acc)}
.kpis{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));margin-bottom:6px}
.kpi{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:14px 16px;box-shadow:var(--sombra);border-top:3px solid var(--jav-azul)}
.kpi:nth-child(2n){border-top-color:var(--jav-oro)}
.kpi .v{font-size:30px;font-weight:700;line-height:1.1;font-variant-numeric:tabular-nums}.kpi .v .chip{font-size:24px;padding:2px 12px}.kpi .l{color:var(--mut);font-size:13px}
.chip{display:inline-block;padding:1px 9px;border-radius:999px;font-size:12px;font-weight:600;white-space:nowrap}
.ok{background:var(--okbg);color:var(--ok)}.warn{background:var(--warnbg);color:var(--warn)}.bad{background:var(--badbg);color:var(--bad)}
.neu{background:var(--grid);color:var(--mut)}
.tw{overflow-x:auto;background:var(--card);border:1px solid var(--bd);border-radius:12px;box-shadow:var(--sombra)}
table{border-collapse:collapse;width:100%;min-width:560px}
th,td{padding:9px 12px;border-bottom:1px solid var(--bd);text-align:left;vertical-align:top}
th{font-size:12px;color:var(--mut);font-weight:700;text-transform:uppercase;letter-spacing:.04em;background:var(--card);position:sticky;top:0}
tr:last-child td{border-bottom:0}tbody tr:hover td{background:color-mix(in srgb,var(--acc) 4%,transparent)}
td.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.aviso{background:var(--jav-oro-suave);color:#3b2f00;border:1px solid #f0d77a;border-left:4px solid var(--jav-oro);border-radius:10px;padding:12px 14px}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]) .aviso{background:#2a2410;color:var(--fg);border-color:#5a4a14}}
ul.lst{margin:6px 0;padding-left:18px}ul.lst li{margin:2px 0}
svg{display:block;max-width:100%}svg text{fill:var(--mut);font-size:11px;font-family:inherit}
svg .eje{stroke:var(--grid)}svg .val{fill:var(--fg);font-weight:600}
.ley{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:13px;color:var(--mut);margin-top:8px}
.ley i{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:6px;vertical-align:-1px}
.mapa td.c{text-align:center;font-weight:700;font-variant-numeric:tabular-nums;min-width:68px}
.mapa .n5{background:color-mix(in srgb,var(--ok) 30%,transparent)}.mapa .n4{background:color-mix(in srgb,var(--ok) 16%,transparent)}
.mapa .n3{background:color-mix(in srgb,var(--s2) 24%,transparent)}.mapa .n2{background:color-mix(in srgb,var(--bad) 22%,transparent)}
.mapa .nh{color:var(--mut);font-weight:400;font-size:12px}
.flujo{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));counter-reset:paso}
.paso{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:14px;position:relative;box-shadow:var(--sombra)}
.paso::before{counter-increment:paso;content:counter(paso);position:absolute;top:-10px;left:12px;background:var(--jav-oro);color:#2b2100;
font-weight:800;font-size:12px;width:22px;height:22px;border-radius:50%;display:grid;place-items:center}
.paso b{display:block;margin:6px 0 4px}.paso p{font-size:13px;color:var(--mut);margin:0}
.lin{display:grid;gap:14px;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr))}
.ent{border-left:4px solid var(--jav-azul)}.ent.prox{border-left-color:var(--jav-oro)}
.peso{display:grid;grid-template-columns:1fr auto;gap:2px 10px;font-size:13px;margin-top:8px}
.peso .b{grid-column:1/-1;height:6px;border-radius:3px;background:var(--grid);overflow:hidden;margin-bottom:6px}
.peso .b span{display:block;height:100%;background:var(--jav-azul)}
.t-auto{background:color-mix(in srgb,var(--s3) 18%,transparent);color:var(--fg)}.t-asistido{background:color-mix(in srgb,var(--s5) 22%,transparent);color:var(--fg)}
.t-humano{background:var(--grid);color:var(--fg)}
.letra{display:inline-grid;place-items:center;width:22px;height:22px;border-radius:6px;font-weight:800;font-size:12px;color:#fff;margin-right:2px}
.lA{background:#1f9d55}.lB{background:#7cb342}.lC{background:#e0a100}.lD{background:#ef6c00}.lE{background:#c62828}.l_{background:var(--mut)}
.mini{display:inline-block;width:70px;height:7px;border-radius:4px;background:var(--grid);overflow:hidden;vertical-align:middle;margin-right:6px}
.mini span{display:block;height:100%}
details summary{cursor:pointer;color:var(--acc);font-weight:600}
.btn{display:inline-block;background:var(--jav-azul);color:#fff;border:0;border-radius:10px;padding:9px 16px;font:inherit;font-weight:700;
text-decoration:none;cursor:pointer}.btn:hover{background:var(--jav-azul-osc)}.btn.sec{background:var(--card);color:var(--acc);border:1px solid var(--bd)}
.btn.peligro{background:var(--bad)}.btn.peq{padding:4px 10px;font-size:13px;border-radius:8px}
.flash{border-radius:10px;padding:10px 14px;margin-bottom:14px}.flash.ok{background:var(--okbg);color:var(--ok)}.flash.bad{background:var(--badbg);color:var(--bad)}
form.f{display:grid;gap:10px}form.f label{font-weight:600;font-size:13px;display:block;margin-bottom:4px}
.f input[type=text],.f input[type=password],.f input[type=date],.f input[type=number],.f select,.f textarea{width:100%;padding:9px 11px;border:1px solid var(--bd);
border-radius:9px;background:var(--bg);color:var(--fg);font:inherit}.f textarea{font-family:ui-monospace,Consolas,monospace;font-size:13px;min-height:420px}
.campos{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(200px,1fr))}
pre.log{background:#0b1220;color:#d6e2ff;border-radius:10px;padding:14px;overflow:auto;max-height:520px;font-size:12.5px;white-space:pre-wrap}
.e-pendiente{background:var(--grid);color:var(--fg)}.e-en_curso{background:color-mix(in srgb,var(--s1) 20%,transparent);color:var(--fg)}
.e-terminada{background:var(--okbg);color:var(--ok)}.e-fallida{background:var(--badbg);color:var(--bad)}.e-cancelada{background:var(--warnbg);color:var(--warn)}
iframe.tablero{width:100%;min-height:1200px;border:1px solid var(--bd);border-radius:12px;background:#fff}
.niveles{display:grid;gap:8px;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));margin-top:10px}
.nivel{border:1px solid var(--bd);border-radius:10px;padding:10px;font-size:13px}.nivel b{display:block}
footer{color:var(--mut);font-size:12px;text-align:center;padding:24px 16px;border-top:1px solid var(--bd)}
@media (max-width:600px){.hero h1{font-size:23px}.marca .c{font-size:16px}.kpi .v{font-size:24px}}
.subnav{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;background:var(--card);border:1px solid var(--bd);
border-radius:12px;padding:8px 10px;margin-bottom:16px;box-shadow:var(--sombra)}
.subnav .grupo{display:flex;gap:6px;flex-wrap:wrap;align-items:center}.subnav .et{font-size:12px;color:var(--mut);font-weight:700;
text-transform:uppercase;letter-spacing:.06em;margin-right:2px}
nav .sep{flex:none;width:1px;background:rgba(255,255,255,.25);margin:8px 6px 4px}
.barra{position:sticky;top:0;z-index:20;box-shadow:0 2px 10px rgba(0,0,0,.18)}
.asigs{display:flex;background:rgba(255,255,255,.1);border:1px solid rgba(255,255,255,.25);border-radius:999px;padding:2px}
.asig{color:#dce6f7;text-decoration:none;font-size:13px;font-weight:700;padding:4px 12px;border-radius:999px}
.asig:hover{color:#fff}.asig.on{background:var(--jav-oro);color:#2b2100}
.tabs{display:flex;gap:6px;flex-wrap:wrap;margin:0 0 14px}
.fam{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(min(100%,230px),1fr))}
.fam .card{border-top:3px solid var(--s1)}.fam .card.masiva{border-top-color:var(--s6)}.fam .card.estilo{border-top-color:var(--s5)}
.fam .card.ritmo{border-top-color:var(--s3)}.fam .card.directa{border-top-color:var(--bad)}
.fam .n{font-size:26px;font-weight:700}
.rep-acc{display:flex;gap:8px;flex-wrap:wrap;align-items:center}.rep-acc .et{font-size:12px;color:var(--mut);font-weight:700}
.seg{display:inline-flex;flex-wrap:wrap;border:1px solid var(--bd);border-radius:9px;overflow:hidden;background:var(--card)}
.seg a{padding:4px 11px;font-size:13px;font-weight:600;color:var(--acc);text-decoration:none;border-left:1px solid var(--bd)}
.seg a:first-child{border-left:0}.seg a:hover{background:var(--bg)}
.seg a.on{background:var(--jav-azul);color:#fff;cursor:default}.seg a.on::before{content:"✓ "}
.vacio{border:1px dashed var(--bd);border-radius:12px;padding:18px;text-align:center;color:var(--mut)}
@media (max-width:600px){main{padding:16px 12px 40px}.barra .in{padding:10px 12px 0}.marca .u{display:none}
.kpis{grid-template-columns:repeat(2,minmax(0,1fr))}.hero{align-items:flex-start}.quien{display:none}}
@media print{.barra,footer,.subnav,.rep-acc,.seg,.btn{display:none!important}body{background:#fff}main{max-width:none;padding:0}
.card,.kpi,.tw{box-shadow:none;break-inside:avoid}}
"""

TITULOS_CHECK = {
    "aporte_historias": "Aporte individual en historias", "ceremonias": "Ceremonias ágiles", "cobertura": "Cobertura de pruebas",
    "codigo_fuente": "Código fuente (evidencia)", "commits_por_sprint": "Commits por sprint", "conventional_commits": "Conventional Commits",
    "diagramas": "Diagramas de diseño", "docker": "Docker y Docker Compose", "equilibrio": "Equilibrio del equipo",
    "estructura": "Estructura del repositorio", "gitflow": "GitFlow", "historias_estructura": "Estructura de las historias de usuario",
    "historias_por_sprint": "Historias por sprint", "hitos": "Milestones", "issues_completas": "Características de las issues",
    "kanban": "Flujo Kanban", "metricas_docs": "Documentación de métricas", "patrones_gof": "Patrones GoF",
    "pipeline_docker": "Pipeline de CI/CD con Docker", "pipeline_pruebas": "Pruebas en el pipeline", "pipelines": "Pipelines de GitHub Actions",
    "postmortem": "Postmortem", "readme": "README", "sms": "Integración de mensajería", "sonar": "SonarQube",
    "sub_issues": "Sub-issues técnicas", "trazabilidad": "Trazabilidad issue – commit – cierre", "versiones": "Versiones y releases", "wiki": "Wiki",
    "modelo_datos": "Modelo de datos", "scripts_sql": "Scripts SQL del esquema", "consultas_sql": "Consultas y lógica en la base",
    "migraciones": "Versionamiento del esquema",
}


# Navegación agrupada: primero lo que se analiza, luego los reportes y al final la operación del agente.
NAV = [("Análisis", [("panorama", "Panorama"), ("equipos", "Equipos"), ("estudiantes", "Estudiantes"), ("agil", "Ágil"),
                     ("calidad", "Sonar"), ("ia", "Uso de IA")]),
       ("Reportes", [("reportes", "Reportes"), ("tableros", "Tableros")]),
       ("Simulador", [("simulador", "Entrevistas"), ("casos", "Caso"), ("grupos", "Grupos")]),
       ("Operación", [("revisiones", "Revisiones"), ("rubricas", "Rúbricas"), ("agente", "El agente")])]

FAVICON = ("data:image/svg+xml," + "%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 48 56'%3E%3Cpath d='M24 2 44 9v18c0 13-8.6 "
           "22.6-20 27C12.6 49.6 4 40 4 27V9z' fill='%232c5697' stroke='%23f2b705' stroke-width='3'/%3E%3C/svg%3E")
NAV_ESTUDIANTE = [("", [("mi-equipo", "Mi equipo"), ("entrevistas", "Entrevistas")])]


def corto(eq: str) -> str:
    """Nombre corto del equipo para botones: FIS_2630_1204_G1 → G1."""
    return eq.rsplit("_", 1)[-1] if "_" in eq else eq


def enlace(r: str, k: str) -> str:
    """Enlace a una sección. La raíz (Panorama) nunca queda como href vacío: eso recargaría la página actual."""
    k = "" if k == "panorama" else k
    return E(f"{r}{k}") if (r or k) else "./"


def seg(opciones, etiqueta: str = "") -> str:
    """Selector con una sola opción elegida. `opciones` = [(href, texto, elegida, title)]."""
    items = "".join(f'<a href="{h}"{" class=on aria-current=true" if on else ""}{f" title={chr(34)}{E(t)}{chr(34)}" if t else ""}>{x}</a>'
                    for h, x, on, t in opciones)
    return f'<span class="seg" role="group"{f" aria-label={chr(34)}{E(etiqueta)}{chr(34)}" if etiqueta else ""}>{items}</span>'


def barra_equipo(r: str, eq: str, equipos: list[str], vista: str, repo: str = "", acciones: str = "") -> str:
    """Subnavegación común de las vistas de un equipo: cambiar de equipo sin perder la vista y cambiar de vista."""
    destino = {"resumen": "equipos", "agil": "agil", "reporte": "reportes/equipo"}
    eqs = seg([(f"{r}{destino[vista]}/{E(e)}", E(corto(e)), e == eq, e) for e in equipos], "Equipo")
    vistas = (seg([(f"{r}equipos/{E(eq)}", "Resumen y rúbrica", vista == "resumen", ""),
                   (f"{r}agil/{E(eq)}", "Metodología ágil", vista == "agil", ""),
                   (f"{r}reportes/equipo/{E(eq)}", "Reporte", vista == "reporte", "")], "Vista")
              + (f'<a class="btn peq sec" href="https://github.com/{E(repo)}">GitHub ↗</a>' if repo else ""))
    return (f'<div class="subnav"><div class="grupo"><span class="et">Equipo</span>{eqs}</div>'
            f'<div class="grupo"><span class="et">Vista</span>{vistas}{acciones}</div></div>')


def pagina(titulo: str, cuerpo: str, r: str = "", activo: str = "", usuario: dict | None = None, aviso: str = "",
           tipo_aviso: str = "ok", refrescar: int = 0, asignaturas: list[dict] | None = None, asignatura: dict | None = None,
           ruta: str = "") -> str:
    """Documento completo. `r` = prefijo relativo hasta la raíz del portal ("", "../", ...).

    `asignaturas` / `asignatura`: lista y asignatura elegida (selector de la barra); `ruta` es la página actual,
    para cambiar de asignatura sin salir de ella.
    """
    rol = (usuario or {}).get("rol")
    personal = usuario is None or rol in ("admin", "colega")
    # Los clientes simulados, los grupos y el caso son de FIS: en otra asignatura no se muestran.
    con_simulador = (asignatura or {}).get("id", "fis") == "fis"
    grupos = ([x for x in NAV if con_simulador or x[0] != "Simulador"]
              + ([("Admin", ([("pruebas", "Pruebas")] if con_simulador else []) + [("admin", "Administración")])] if rol == "admin" else [])
              ) if personal else NAV_ESTUDIANTE
    pie = "Las notas son sugerencias: la calificación la decide el profesor." if personal else marca.CURSO
    nav = '<span class="sep"></span>'.join(
        "".join(f'<a href="{enlace(r, k)}"{" class=on aria-current=page" if k == activo else ""}>{n}</a>' for k, n in items)
        for _, items in grupos)
    quien = (f'<span class="quien"><a href="{r}cuenta" title="Mi cuenta">{E(usuario["nombre"])}</a></span>' if usuario else "")
    salir = (f'<form method="post" action="{r}salir" class="enlinea"><input type="hidden" name="csrf" value="{E(usuario.get("csrf", ""))}">'
             f'<button class="salir">Salir</button></form>') if usuario else ""
    asig = asignatura or {}
    selector = ""
    if asignaturas and len(asignaturas) > 1:
        # Al cambiar de asignatura se vuelve a la sección (no al detalle de un equipo de la otra asignatura).
        seccion = (ruta or "").split("/")[0]
        selector = '<div class="asigs" role="group" aria-label="Asignatura">' + "".join(
            f'<a class="asig{" on" if a["id"] == asig.get("id") else ""}" href="{enlace(r, seccion)}?asignatura={E(a["id"])}" '
            f'title="{E(a["nombre"])}">{E(a.get("sigla") or a["id"])}</a>' for a in asignaturas) + "</div>"
    curso = E(asig.get("nombre") or marca.CURSO)
    msj = f'<div class="flash {tipo_aviso}" role="status">{aviso}</div>' if aviso else ""
    meta = f'<meta http-equiv="refresh" content="{refrescar}">' if refrescar else ""
    return f"""<!doctype html><html lang="es"><head><meta charset="utf-8">{meta}
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow">
<link rel="icon" href="{FAVICON}"><title>{E(titulo)} · {marca.PRODUCTO}</title><style>{CSS}</style></head>
<body><header class="barra"><div class="in"><div class="fila">
<a class="marca" href="{r or './'}">{marca.escudo(42)}<span><span class="u">{marca.UNIVERSIDAD}</span><br>
<span class="c">{curso}</span></span></a><div class="fila" style="gap:10px">{selector}{quien}{salir}</div></div>
<nav aria-label="Secciones">{nav}</nav></div></header>
<main>{msj}{cuerpo}</main><footer>{marca.PRODUCTO} · {marca.FACULTAD}<br>
{pie}</footer>
</body></html>"""


def _hero(kicker: str, titulo: str, sub: str = "", derecha: str = "") -> str:
    return (f'<div class="hero"><div><div class="kicker">{kicker}</div><h1>{titulo}</h1>'
            + (f'<p class="mut" style="margin:6px 0 0">{sub}</p>' if sub else "") + f"</div>{derecha}</div>")


def _kpis(items: list[tuple[str, str]]) -> str:
    return '<div class="kpis">' + "".join(f'<div class="kpi"><div class="v">{v}</div><div class="l">{E(l)}</div></div>'
                                          for v, l in items) + "</div>"


def _tabla(encabezados: list[str], filas: list[list], numericas: set[int] = frozenset(), clase: str = "") -> str:
    if not filas:
        return '<p class="mut">Sin datos.</p>'
    th = "".join(f"<th>{E(h)}</th>" for h in encabezados)
    tr = "".join("<tr>" + "".join(f'<td class="n">{c}</td>' if i in numericas else f"<td>{c}</td>" for i, c in enumerate(f)) + "</tr>"
                 for f in filas)
    return f'<div class="tw"><table class="{clase}"><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table></div>'


def _clase_nota(v) -> str:
    return "neu" if v is None else "ok" if float(v) >= 4 else "warn" if float(v) >= 3 else "bad"


def _chip_nota(v) -> str:
    if v is None:
        return '<span class="mut">—</span>'
    return f'<span class="chip {_clase_nota(v)}">{float(v):.2f}</span>'


def chip_pct(v, bueno=0.8, medio=0.5) -> str:
    if v is None:
        return '<span class="chip neu">—</span>'
    v = float(v)
    return f'<span class="chip {"ok" if v >= bueno else "warn" if v >= medio else "bad"}">{v * 100:.0f}%</span>'


def _agil_corto(a: dict | None, r: str, eq: str) -> str:
    """Estado ágil de un equipo en una línea, con enlace a su vista ágil."""
    if not a:
        return '<span class="mut">sin análisis ágil</span>'
    activo = '<span class="chip ok">sprint en curso</span>' if a["sprint_activo"] else '<span class="chip bad">sin sprint en curso</span>'
    altos = int(a.get("ia_llm_altos") or 0)
    ia = f' <span class="chip {"bad" if altos >= 10 else "warn" if altos else "ok"}" title="registros de ceremonias con indicio fuerte de IA">{altos} con IA</span>'
    return f'<a href="{r}agil/{E(eq)}">{chip_pct(a["cumplimiento"])}</a> {activo}{ia}'


def _sonar_corto(s: dict | None, r: str) -> str:
    if not s:
        return '<span class="mut">sin análisis</span>'
    if s.get("error"):
        return '<span class="chip bad">falló</span>'
    return f'<a href="{r}calidad" style="text-decoration:none">{_chip_qg(s.get("quality_gate"))} ' \
           f'{_letra(s.get("mantenibilidad"))}{_letra(s.get("fiabilidad"))}{_letra(s.get("seguridad"))}</a>'


def _chip_ia(directas: int, indirectas: int) -> str:
    if directas:
        return f'<span class="chip bad">{directas} evidencia(s) directa(s)</span>'
    if indirectas:
        return f'<span class="chip warn">sin evidencia directa · {indirectas} señal(es)</span>'
    return '<span class="chip ok">sin evidencia ni señales</span>'


# ---------------------------------------------------------------- gráficas SVG
def _color_nota(v) -> str:
    return {"ok": "var(--ok)", "warn": "var(--s2)", "bad": "var(--bad)"}.get(_clase_nota(v), "var(--mut)")


def _barras(puntos: list[tuple[str, float]], ancho=640, alto=140, unidad="commits") -> str:
    """Columnas por semana (semana, valor)."""
    if not puntos:
        return f'<p class="mut">Sin {unidad}.</p>'
    maximo = max(v for _, v in puntos) or 1
    paso = ancho / len(puntos)
    util = alto - 34
    guias = "".join(f'<line class="eje" x1="0" x2="{ancho}" y1="{alto - 18 - util * k / 4:.1f}" y2="{alto - 18 - util * k / 4:.1f}"/>'
                    for k in range(1, 5))
    barras = "".join(
        f'<rect x="{i * paso + paso * .12:.1f}" y="{alto - 18 - (v / maximo) * util:.1f}" width="{max(paso * .76, 2):.1f}" '
        f'height="{(v / maximo) * util:.1f}" rx="3" fill="url(#gb)"><title>{E(s)}: {int(v)} {unidad}</title></rect>'
        for i, (s, v) in enumerate(puntos))
    etiquetas = "".join(f'<text x="{i * paso + paso / 2:.1f}" y="{alto - 4}" text-anchor="middle">{E(s[5:])}</text>'
                        for i, (s, _) in enumerate(puntos) if len(puntos) <= 16 or i % 2 == 0)
    return (f'<svg viewBox="0 0 {ancho} {alto}" width="100%" role="img" aria-label="{E(unidad)} por semana">'
            f'<defs><linearGradient id="gb" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="var(--s1)"/>'
            f'<stop offset="1" stop-color="var(--s1)" stop-opacity=".55"/></linearGradient></defs>'
            f'<text x="0" y="10">máx. {int(maximo)}</text>{guias}{barras}{etiquetas}</svg>')


def _barras_h(items: list[tuple[str, float | None, str]], maximo: float = 5.0, ancho: int = 560) -> str:
    """Barras horizontales de pre-nota (etiqueta, valor, enlace)."""
    if not items:
        return '<p class="mut">Sin datos.</p>'
    fila, izq = 30, 200
    alto = fila * len(items) + 22
    util = ancho - izq - 50
    partes = [f'<line class="eje" x1="{izq + util * k / 5:.1f}" x2="{izq + util * k / 5:.1f}" y1="0" y2="{alto - 18}"/>'
              f'<text x="{izq + util * k / 5:.1f}" y="{alto - 4}" text-anchor="middle">{k}</text>' for k in range(0, 6)]
    for i, (etq, v, enlace) in enumerate(items):
        y = i * fila + 6
        texto = E(etq if len(etq) <= 30 else etq[:29] + "…")
        partes.append(f'<a href="{E(enlace)}"><text x="{izq - 8}" y="{y + 15}" text-anchor="end" style="fill:var(--fg)">{texto}</text></a>'
                      if enlace else f'<text x="{izq - 8}" y="{y + 15}" text-anchor="end">{texto}</text>')
        if v is None:
            partes.append(f'<text x="{izq + 4}" y="{y + 15}">sin pre-nota</text>')
            continue
        w = max(util * float(v) / maximo, 2)
        partes.append(f'<rect x="{izq}" y="{y}" width="{w:.1f}" height="20" rx="4" fill="{_color_nota(v)}"><title>{E(etq)}: {float(v):.2f}</title></rect>'
                      f'<text class="val" x="{izq + w + 6:.1f}" y="{y + 15}">{float(v):.2f}</text>')
    return (f'<svg viewBox="0 0 {ancho} {alto}" width="100%" style="max-width:{ancho}px" role="img" aria-label="Puntajes">'
            f'{"".join(partes)}</svg>')


def _lineas(series: dict[str, list[tuple[dt.date, float]]], ancho=600, alto=230, maximo=5.0) -> str:
    """Evolución de la pre-nota por equipo (una línea por equipo)."""
    puntos = [p for s in series.values() for p in s if p[1] is not None]
    if not puntos:
        return '<p class="mut">Aún no hay historia de revisiones.</p>'
    dias = sorted({d for d, _ in puntos})
    izq, der, arr, aba = 30, 12, 10, 26
    w, h = ancho - izq - der, alto - arr - aba
    x = (lambda d: izq + w / 2) if len(dias) == 1 else (lambda d: izq + w * (d - dias[0]).days / max((dias[-1] - dias[0]).days, 1))
    y = lambda v: arr + h * (1 - float(v) / maximo)
    partes = [f'<line class="eje" x1="{izq}" x2="{ancho - der}" y1="{y(k):.1f}" y2="{y(k):.1f}"/><text x="{izq - 6}" y="{y(k) + 4:.1f}" text-anchor="end">{k}</text>'
              for k in range(0, 6)]
    marcas = dias if len(dias) <= 8 else dias[:: max(len(dias) // 6, 1)]
    partes += [f'<text x="{x(d):.1f}" y="{alto - 6}" text-anchor="middle">{d:%d/%m}</text>' for d in marcas]
    ley = []
    for i, (nombre, serie) in enumerate(sorted(series.items())):
        c = SERIES[i % len(SERIES)]
        s = [(d, v) for d, v in serie if v is not None]
        if not s:
            continue
        pts = " ".join(f"{x(d):.1f},{y(v):.1f}" for d, v in s)
        partes.append(f'<polyline points="{pts}" fill="none" stroke="{c}" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>')
        partes += [f'<circle cx="{x(d):.1f}" cy="{y(v):.1f}" r="3.5" fill="var(--card)" stroke="{c}" stroke-width="2">'
                   f'<title>{E(nombre)} · {d:%d/%m}: {float(v):.2f}</title></circle>' for d, v in s]
        ley.append(f'<span><i style="background:{c}"></i>{E(nombre)}</span>')
    return (f'<svg viewBox="0 0 {ancho} {alto}" width="100%" role="img" aria-label="Evolución de la pre-nota">{"".join(partes)}</svg>'
            f'<div class="ley">{"".join(ley)}</div>')


def _dona(partes: list[tuple[str, float, str]], centro: str = "", sub: str = "", tam: int = 150) -> str:
    """Gráfica de dona con leyenda (etiqueta, valor, color)."""
    total = sum(v for _, v, _ in partes)
    if not total:
        return '<p class="mut">Sin datos.</p>'
    r, grosor = 54, 20
    circ = 2 * 3.141592653589793 * r
    arcos, acumulado = [], 0.0
    for etq, v, c in partes:
        if v <= 0:
            continue
        largo = circ * v / total
        arcos.append(f'<circle r="{r}" cx="75" cy="75" fill="none" stroke="{c}" stroke-width="{grosor}" '
                     f'stroke-dasharray="{largo:.2f} {circ - largo:.2f}" stroke-dashoffset="{-acumulado:.2f}" transform="rotate(-90 75 75)">'
                     f'<title>{E(etq)}: {v:g} ({100 * v / total:.0f}%)</title></circle>')
        acumulado += largo
    ley = "".join(f'<span><i style="background:{c}"></i>{E(etq)} · <b>{v:g}</b></span>' for etq, v, c in partes if v > 0)
    return (f'<div style="display:flex;gap:18px;align-items:center;flex-wrap:wrap">'
            f'<svg viewBox="0 0 150 150" width="{tam}" height="{tam}" role="img" aria-label="{E(sub or centro)}">'
            f'<circle r="{r}" cx="75" cy="75" fill="none" stroke="var(--grid)" stroke-width="{grosor}"/>{"".join(arcos)}'
            f'<text x="75" y="78" text-anchor="middle" class="val" style="font-size:24px">{E(centro)}</text>'
            f'<text x="75" y="96" text-anchor="middle">{E(sub)}</text></svg>'
            f'<div class="ley" style="flex-direction:column;margin:0">{ley}</div></div>')


def _mapa_calor(equipos: list[str], criterios: list[str], celdas: dict, enlace=lambda eq: "") -> str:
    """Tabla equipo × criterio coloreada por puntaje."""
    if not equipos or not criterios:
        return '<p class="mut">Sin datos.</p>'
    filas = []
    for eq in equipos:
        fila = [f'<a href="{E(enlace(eq))}">{E(eq)}</a>' if enlace(eq) else E(eq)]
        for cr in criterios:
            v = celdas.get((eq, cr))
            if v is None:
                fila.append('<span class="nh">profesor</span>')
            else:
                fila.append(f"{float(v):.1f}")
        filas.append(fila)
    th = "".join(f"<th>{E(h)}</th>" for h in ["Equipo"] + criterios)

    def celda(i, c, eq):
        if i == 0:
            return f"<td>{c}</td>"
        v = celdas.get((eq, criterios[i - 1]))
        k = "nh" if v is None else "n5" if v >= 4.5 else "n4" if v >= 4 else "n3" if v >= 3 else "n2"
        return f'<td class="c {k}">{c}</td>'

    tr = "".join("<tr>" + "".join(celda(i, c, eq) for i, c in enumerate(f)) + "</tr>" for eq, f in zip(equipos, filas))
    return f'<div class="tw"><table class="mapa"><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table></div>'


def _letra(v) -> str:
    return f'<span class="letra l{E(v) if v in ("A", "B", "C", "D", "E") else "_"}" title="{E(str(v or "sin dato"))}">{E(v or "?")}</span>'


def _mini(v, maximo=100.0, umbral=80.0) -> str:
    if v is None:
        return '<span class="mut">—</span>'
    v = float(v)
    color = "var(--ok)" if v >= umbral else "var(--s2)" if v >= umbral * .75 else "var(--bad)"
    return f'<span class="mini"><span style="width:{min(v / maximo, 1) * 100:.0f}%;background:{color}"></span></span>{v:.1f}%'


def _chip_qg(qg) -> str:
    return {"OK": '<span class="chip ok">aprobado</span>', "ERROR": '<span class="chip bad">no aprobado</span>'}.get(
        qg, '<span class="chip neu">sin dato</span>')


def _enlace_sonar(s: dict) -> str:
    if not s.get("url") or not s.get("clave"):
        return E(s.get("servidor") or "—")
    return f'<a href="{E(s["url"])}/dashboard?id={E(s["clave"])}">{E(s["servidor"])}</a>'


def _fila_interno(s: dict, r: str, enlace_equipo: str = "") -> list:
    """Fila del análisis interno: enlaza al SonarQube del curso publicado en el portal (/sonar/)."""
    if s.get("error"):
        return ([enlace_equipo] if enlace_equipo else []) + [f'<span class="chip bad">falló</span> {E(s["error"][:160])}'] + [""] * 7
    fila = _fila_sonar({**s, "url": None})
    fila[0] = f'<a href="{r}sonar/dashboard?id={E(s["clave"])}">perfil del curso</a> · <code>{E((s.get("commit") or "")[:7])}</code>'
    fila[-1] = f'{E(s.get("entrega") or "")} · {s["actualizado"]:%d/%m %H:%M}' if s.get("actualizado") else "—"
    return ([enlace_equipo] if enlace_equipo else []) + fila


ENC_INTERNO = ["Análisis", "Quality gate", "Cobertura*", "Mant. · Fiab. · Seg.", "Bugs / Vuln. / Smells / Hotspots",
               "Deuda técnica", "Duplicación", "Entrega · fecha"]


def _fila_sonar(s: dict, enlace_equipo: str = "") -> list:
    deuda = int(s.get("deuda_min") or 0)
    nw = lambda x: f'<span style="white-space:nowrap">{x}</span>'
    fila = [_enlace_sonar(s), _chip_qg(s.get("quality_gate")), nw(_mini(s.get("cobertura"))),
            nw(_letra(s.get("mantenibilidad")) + _letra(s.get("fiabilidad")) + _letra(s.get("seguridad"))),
            f'{s.get("bugs") or 0} / {s.get("vulnerabilidades") or 0} / {s.get("code_smells") or 0} / {s.get("hotspots") or 0}',
            nw(f"{deuda // 60} h {deuda % 60:02d} min"), f'{float(s["duplicacion"]):.1f}%' if s.get("duplicacion") is not None else "—",
            nw(f'{s.get("analisis") or 0} · último {s["ultimo_analisis"]:%d/%m}') if s.get("ultimo_analisis") else '<span class="mut">sin análisis</span>']
    return ([enlace_equipo] if enlace_equipo else []) + fila


ENC_SONAR = ["Servidor", "Quality gate", "Cobertura", "Mant. · Fiab. · Seg.", "Bugs / Vuln. / Smells / Hotspots",
             "Deuda técnica", "Duplicación", "Análisis"]


def _gh(repo: str, ref: str) -> str:
    ref = ref.strip()
    if ref.startswith("#"):
        return f'<a href="https://github.com/{E(repo)}/issues/{E(ref[1:])}">{E(ref)}</a>'
    if len(ref) >= 7 and all(ch in "0123456789abcdef" for ch in ref.lower()):
        return f'<a href="https://github.com/{E(repo)}/commit/{E(ref)}"><code>{E(ref)}</code></a>'
    return f"<code>{E(ref)}</code>"


def _consultar(cur, sql: str, *args) -> list[dict]:
    cur.execute(sql, args)
    columnas = [d.name for d in cur.description]
    return [dict(zip(columnas, fila)) for fila in cur.fetchall()]


def _num(n) -> str:
    return f"{int(n or 0):,}".replace(",", ".")


# ---------------------------------------------------------------- página del agente
GRUPOS = [
    ("Gestión ágil del proyecto", "Issues, tablero Kanban, historias de usuario, sprints y retrospectivas.",
     {"issues_completas", "kanban", "historias_estructura", "ceremonias", "hitos", "sub_issues", "aporte_historias",
      "historias_por_sprint", "commits_por_sprint", "equilibrio", "postmortem"}),
    ("Repositorio y código", "Estructura, GitFlow, Conventional Commits, trazabilidad commit → historia y código fuente.",
     {"estructura", "readme", "wiki", "gitflow", "conventional_commits", "trazabilidad", "codigo_fuente", "versiones"}),
    ("Diseño y arquitectura", "Diagramas, coherencia con el código y patrones de diseño GoF.",
     {"diagramas", "patrones_gof"}),
    ("Calidad y DevOps", "Pipelines, pruebas y cobertura, SonarCloud, Docker y despliegue.",
     {"pipelines", "docker", "pipeline_docker", "cobertura", "pipeline_pruebas", "sonar", "metricas_docs", "sms"}),
    ("Bases de datos", "Modelo entidad-relación y relacional, scripts DDL, consultas, vistas, procedimientos y migraciones.",
     {"modelo_datos", "scripts_sql", "consultas_sql", "migraciones"}),
]
TIPOS = {"auto": "Medible en GitHub", "asistido": "Indicadores + lectura con IA", "humano": "Lo decide el profesor"}


def _pagina_agente(cfg: dict, rubricas: dict, resumen: dict) -> str:
    hoy = dt.date.today().isoformat()
    entregas = sorted((cfg.get("entregas") or {}).items(), key=lambda kv: kv[1]["fecha"])
    proxima = next((k for k, v in entregas if v["fecha"] >= hoy), None)
    revisados = set()
    tarjetas = []
    for clave, ent in entregas:
        rub = rubricas.get(clave) or {}
        crit = rub.get("criterios", [])
        for c in crit:
            revisados |= set(c.get("checks", []))
        pesos = "".join(
            f'<span>{E(c["nombre"])} <span class="chip t-{E(c["tipo"])}">{E(c["tipo"])}</span></span><b>{float(c["peso"]) * 100:.0f}%</b>'
            f'<span class="b"><span style="width:{min(float(c["peso"]) * 300, 100):.0f}%"></span></span>' for c in crit)
        estado = ("<span class='chip warn'>próxima</span>" if clave == proxima
                  else "<span class='chip ok'>cerrada</span>" if ent["fecha"] < hoy else "<span class='chip neu'>pendiente</span>")
        tarjetas.append(f'<div class="card ent{" prox" if clave == proxima else ""}"><div class="fila"><h3><a href="rubricas/{E(clave)}">{E(rub.get("nombre", clave))}</a></h3>{estado}</div>'
                        f'<div class="mut" style="font-size:13px">Corte: {dt.date.fromisoformat(ent["fecha"]):%d/%m/%Y}</div>'
                        f'<div class="peso">{pesos}</div></div>')
    grupos = "".join(
        f'<div class="card"><h3>{E(n)}</h3><p class="mut" style="font-size:14px">{E(d)}</p>'
        f'<div class="mut" style="font-size:12px">{len(ids & revisados)} verificaciones en las rúbricas</div></div>'
        for n, d, ids in GRUPOS)
    tipos = "".join(f'<span><span class="chip t-{k}">{k}</span> {E(v)}</span>' for k, v in TIPOS.items())
    flujo = [
        ("Recolecta", "Lee de GitHub (solo lectura) commits, ramas, issues, PR, revisiones, Actions, Wiki, tablero y SonarCloud."),
        ("Verifica", "Compara la evidencia contra la rúbrica de la entrega con indicadores deterministas y reproducibles."),
        ("Interpreta", "La IA lee historias, diagramas, patrones y postmortem con alias, nunca con nombres de estudiantes."),
        ("Propone", "Pre-nota por criterio con su evidencia, factor de aporte individual y preguntas de sustentación."),
        ("Decide el profesor", "Nada se califica solo: el profesor revisa, ajusta y califica en la sustentación oral."),
    ]
    pasos = "".join(f'<div class="paso"><b>{E(t)}</b><p>{E(d)}</p></div>' for t, d in flujo)
    return (_hero(f"Primer agente de apoyo docente · {E(cfg.get('sigla') or cfg.get('curso') or 'FIS')}", "Un revisor formativo para los proyectos de la asignatura",
                  "Acompaña la revisión de código, arquitectura y proceso ágil de los equipos, entrega a entrega.")
            + _kpis([(str(resumen.get("equipos", 0)), "equipos revisados"), (str(resumen.get("estudiantes", 0)), "estudiantes"),
                     (str(len(entregas)), "entregas con rúbrica"), (str(len(revisados)), "verificaciones automáticas")])
            + f"""<h2>Cómo trabaja</h2><div class="flujo">{pasos}</div>
<h2>Qué revisa</h2><div class="grid">{grupos}</div>
<h2>Las entregas y sus rúbricas</h2><div class="ley" style="margin:0 0 12px">{tipos}</div><div class="lin">{''.join(tarjetas)}</div>
<h2>Principios</h2><div class="grid">
<div class="card"><h3>Formativo, no sancionatorio</h3><p class="mut">A los equipos les muestra lo que se ve en su repositorio y les deja
preguntas para discutir. Nunca les da la nota ni la solución.</p></div>
<div class="card"><h3>Evidencia antes que opinión</h3><p class="mut">Cada pre-nota trae los indicadores y los commits, issues o PR que la
sustentan, con enlace a GitHub.</p></div>
<div class="card"><h3>No «detecta IA»</h3><p class="mut">Marca evidencia directa y señales de proceso, y las convierte en preguntas para
la sustentación, donde se premia entender el propio trabajo.</p></div>
<div class="card"><h3>Privacidad</h3><p class="mut">Datos de estudiantes solo en el servidor del curso. A la IA se le envían alias,
nunca nombres, usuarios ni correos.</p></div></div>""")


# ---------------------------------------------------------------- datos en vivo
class Datos:
    """Todo lo que muestran las páginas, leído de PostgreSQL en cada petición."""

    def __init__(self, cur, asignatura: str | None = None, prefijo: str = ""):
        base = lambda sql, *a: _consultar(cur, sql, *a)
        self.asignatura = asignatura
        # Solo los equipos de la asignatura elegida (FIS, Bases de Datos…) y del período que se mira: el prefijo del repo los distingue.
        self.equipos_asig = {r["equipo"] for r in base("SELECT DISTINCT equipo FROM fis.revisiones WHERE asignatura = %s", asignatura)} if asignatura else None
        q = lambda sql, *a: [f for f in base(sql, *a) if "equipo" not in f or (f["equipo"].startswith(prefijo) and (self.equipos_asig is None or f["equipo"] in self.equipos_asig))]
        self.revisiones = q("SELECT * FROM fis.v_revision_actual ORDER BY equipo, entrega")
        self.vacio = not self.revisiones
        if self.vacio:
            # Asignatura sin revisiones todavía: todas las vistas deben poder mostrarse vacías.
            for nombre in ("rev_eq", "equipo_de", "sonar_eq", "sonar_int", "agil", "actividad", "ap_eq", "crit_eq", "fal_eq",
                           "hist_eq", "ia_eq", "ia_lg", "nombre_entrega", "preg_lg", "rec_lg", "repo_de", "revisada", "sem_eq",
                           "sem_lg", "sen_eq", "sen_lg", "top_lg"):
                setattr(self, nombre, {})
            self.criterios, self.entregas, self.ia_ceremonias, self.uso_ia = [], [], [], []
            self.ent_actual = None
            return
        historia = q("""SELECT DISTINCT ON (equipo, entrega, revisada::date) equipo, entrega, entrega_nombre,
                               revisada::date AS dia, pre_nota
                        FROM fis.revisiones ORDER BY equipo, entrega, revisada::date, id DESC""")
        self.criterios = q("SELECT * FROM fis.v_criterios ORDER BY equipo, entrega, orden")
        fallas = q("SELECT equipo, entrega, criterio, verificacion, indicador FROM fis.v_indicadores WHERE cumple = false ORDER BY equipo, entrega")
        aporte = q("SELECT * FROM fis.v_aporte ORDER BY equipo, entrega, commits DESC")
        record = q("""SELECT DISTINCT ON (a.login, r.entrega, r.revisada::date) a.login, r.equipo, r.entrega, r.entrega_nombre,
                             r.hasta, r.revisada::date AS dia, a.commits, a.semanas_activas, a.semanas_equipo, a.issues_cerradas,
                             a.prs, a.revisiones, a.lineas, a.indice_aporte, a.factor_sugerido
                      FROM fis.aporte a JOIN fis.revisiones r ON r.id = a.revision_id
                      ORDER BY a.login, r.entrega, r.revisada::date, r.id DESC""")
        uso_ia = q("SELECT * FROM fis.v_uso_ia ORDER BY equipo, entrega, nivel, login")
        senales = q("SELECT * FROM fis.v_senales ORDER BY equipo, entrega, login")
        preguntas = q("SELECT * FROM fis.v_preguntas ORDER BY equipo, entrega, login, orden")
        semanas = q("SELECT equipo, login, semana, commits, lineas FROM fis.v_commits_semana ORDER BY semana")
        commits_top = q("""SELECT * FROM (SELECT repo, equipo, login, sha, fecha, mensaje, adiciones,
                                  row_number() OVER (PARTITION BY repo, login ORDER BY fecha DESC) AS n
                           FROM fis.commits WHERE NOT es_merge) t WHERE n <= 12""")
        self.sonar_eq = {r["equipo"]: r for r in q("SELECT * FROM fis.sonar")}
        self.sonar_int = {r["equipo"]: r for r in q("SELECT * FROM fis.sonar_interno")}
        self.agil = {r["equipo"]: r for r in q("SELECT * FROM fis.agil_resumen")}
        # Registros de ceremonias con estilo de texto generado, por autor (para la página de uso de IA y los reportes).
        self.ia_ceremonias = q("""SELECT equipo, autor, count(*) AS n FROM fis.agil_registros
                                  WHERE coalesce(ia_llm, 0) >= 0.7 OR coalesce(ia_estilo, 0) >= 0.6 GROUP BY equipo, autor""")
        self.actividad = {r["equipo"]: r for r in q("""
            SELECT equipo, count(*) FILTER (WHERE NOT es_merge) AS commits,
                   round(100.0 * avg(convencional::int) FILTER (WHERE NOT es_merge)) AS conv,
                   round(100.0 * avg(referencia_issue::int) FILTER (WHERE NOT es_merge)) AS ref,
                   max(fecha) AS ultimo FROM fis.commits GROUP BY equipo""")}
        self.revisada = {r["equipo"]: r["revisada"] for r in q("SELECT equipo, max(revisada) AS revisada FROM fis.revisiones GROUP BY equipo")}

        # Uso de IA y señales: solo la revisión más reciente de cada equipo (ya incluye todos los commits).
        self.nombre_entrega = {r["entrega"]: r["entrega_nombre"] for r in self.revisiones}
        ultima_de = {}
        for r in self.revisiones:
            if r["equipo"] not in ultima_de or str(r["hasta"]) > str(ultima_de[r["equipo"]][1]):
                ultima_de[r["equipo"]] = (r["entrega"], r["hasta"])
        vigente = lambda f: ultima_de.get(f["equipo"], (None,))[0] == f["entrega"]
        self.uso_ia = [f for f in uso_ia if vigente(f)]
        senales = [f for f in senales if vigente(f)]

        por = lambda filas, *claves: _agrupar(filas, claves)
        self.rev_eq, self.crit_eq, self.fal_eq = por(self.revisiones, "equipo"), por(self.criterios, "equipo", "entrega"), por(fallas, "equipo", "entrega")
        self.ap_eq, self.ia_eq, self.sen_eq = por(aporte, "equipo"), por(self.uso_ia, "equipo"), por(senales, "equipo")
        self.preg_lg, self.rec_lg, self.ia_lg = por(preguntas, "login"), por(record, "login"), por(self.uso_ia, "login")
        self.sem_lg, self.sem_eq, self.top_lg, self.hist_eq = por(semanas, "login"), por(semanas, "equipo"), por(commits_top, "login"), por(historia, "equipo")
        self.sen_lg = por(senales, "login")
        self.repo_de = {r["equipo"]: r["repo"] for r in self.revisiones}
        self.equipo_de = {}
        for a in aporte:
            self.equipo_de.setdefault(a["login"], a["equipo"])
        self.entregas = sorted({(r["entrega"], r["entrega_nombre"]) for r in self.revisiones})
        self.ent_actual = max((e for e, _ in self.entregas), default=None)

    @staticmethod
    def ia_cuenta(filas):
        d = {(f["tipo"], f["login"], f["detalle"]) for f in filas if f["nivel"] == "directa"}
        i = {(f["tipo"], f["login"]) for f in filas if f["nivel"] == "indirecta"}
        return len(d), len(i)


def _sin_datos(r: str, titulo: str) -> str:
    return _hero("Aún no hay revisiones", titulo) + (
        f'<div class="aviso">Todavía no hay revisiones guardadas. Puede <a href="{r}revisiones">lanzar una revisión ahora</a>; '
        f'mientras tanto, vea <a href="{r}agente">qué hace el agente</a>.</div>')


# ---------------------------------------------------------------- páginas
def panorama(d: Datos, cfg: dict, r: str) -> str:
    if d.vacio:
        return _sin_datos(r, "Panorama del curso")
    ia_cuenta = Datos.ia_cuenta
    ent = d.ent_actual
    nombre_actual = E(dict(d.entregas).get(ent, ""))
    tarjetas = []
    for eq, filas in d.rev_eq.items():
        di, ii = ia_cuenta(d.ia_eq.get(eq, []))
        notas = "".join(f'<div class="fila" style="margin:3px 0"><span>{E(f["entrega_nombre"])}</span>{_chip_nota(f["pre_nota"])}</div>' for f in filas)
        act = d.actividad.get(eq, {})
        tarjetas.append(f"""<div class="card"><h3><a href="{r}equipos/{E(eq)}">{E(eq)}</a></h3>
<div class="mut" style="font-size:13px">{filas[0]['integrantes']} integrantes · {_num(act.get('commits'))} commits · último {E(str(act.get('ultimo') or '')[:10])}</div>
<div style="margin:10px 0">{notas}</div>
<div class="fila" style="margin:3px 0"><span>Ágil</span><span>{_agil_corto(d.agil.get(eq), r, eq)}</span></div>
<div class="fila" style="margin:3px 0"><span>Sonar interno</span><span>{_sonar_corto(d.sonar_int.get(eq), r)}</span></div>
<div style="margin-top:8px">{_chip_ia(di, ii)}</div></div>""")
    barras_eq = _barras_h([(eq, next((f["pre_nota"] for f in filas if f["entrega"] == ent), None), f"{r}equipos/{eq}")
                           for eq, filas in d.rev_eq.items()])
    series = {eq: [(f["dia"], f["pre_nota"]) for f in filas if f["entrega"] == ent] for eq, filas in d.hist_eq.items()}
    nombres_cr, celdas = [], {}
    for c in d.criterios:
        if c["entrega"] != ent:
            continue
        if c["criterio"] not in nombres_cr:
            nombres_cr.append(c["criterio"])
        if c["puntaje"] is not None:
            celdas[(c["equipo"], c["criterio"])] = float(c["puntaje"])
    hallazgos = []
    for eq in d.rev_eq:
        ultima = max((e for e, _ in d.entregas if (eq, e) in d.fal_eq), default=None)
        if ultima:
            hallazgos.append([f'<a href="{r}equipos/{E(eq)}">{E(eq)}</a>', E(dict(d.entregas)[ultima]),
                              "<ul class='lst'>" + "".join(f"<li>{E(f['indicador'])}</li>" for f in d.fal_eq[(eq, ultima)][:5]) + "</ul>"])
    notas_act = [float(x["pre_nota"]) for x in d.revisiones if x["entrega"] == ent and x["pre_nota"] is not None]
    promedio = sum(notas_act) / len(notas_act) if notas_act else None
    total_d = sum(ia_cuenta(v)[0] for v in d.ia_eq.values())
    ultima_rev = max(d.revisada.values()) if d.revisada else None
    return (_hero(f"Período {E(str(cfg.get('periodo', '')))} · {nombre_actual}", "Panorama del curso",
                  f"Datos en vivo de la base del agente. Última revisión: {ultima_rev:%d/%m/%Y %H:%M}." if ultima_rev else "",
                  f'<a class="btn" href="{r}revisiones">Revisar ahora</a>')
            + _kpis([(str(len(d.rev_eq)), "equipos"), (str(len(d.equipo_de)), "estudiantes"),
                     (_num(sum(int(a.get("commits") or 0) for a in d.actividad.values())), "commits revisados"),
                     (f"{promedio:.2f}" if promedio is not None else "—", f"pre-nota promedio · {dict(d.entregas).get(ent, '')}"),
                     (str(total_d), "evidencias directas de IA")])
            + f"""<div class="aviso" style="margin-top:14px"><b>Uso de IA:</b> {'ningún equipo tiene evidencia directa de herramientas de IA en GitHub' if not total_d else f'{total_d} evidencia(s) directa(s)'}.
<a href="{r}ia">Ver el detalle por estudiante</a>.</div>
<div class="g2" style="margin-top:14px"><div class="card"><h3>Pre-nota por equipo · {nombre_actual}</h3>{barras_eq}</div>
<div class="card"><h3>Evolución de la pre-nota · {nombre_actual}</h3>{_lineas(series)}</div></div>
<h2>Mapa de criterios · {nombre_actual}</h2><p class="mut">Puntaje sugerido por criterio (0 a 5). «profesor» = criterio que solo califica el profesor.
<a href="{r}rubricas/{E(ent or '')}">Ver la rúbrica</a>.</p>
{_mapa_calor(list(d.rev_eq), nombres_cr, celdas, lambda eq: f"{r}equipos/{eq}")}
<h2>Equipos</h2><p class="mut">Cada tarjeta resume pre-nota, metodología ágil y calidad del código.
La comparación completa está en <a href="{r}equipos">Equipos</a>, <a href="{r}agil">Ágil</a> y <a href="{r}calidad">Sonar</a>.</p>
<div class="grid">{''.join(tarjetas)}</div>
<h2>Hallazgos principales (última entrega revisada)</h2>{_tabla(['Equipo', 'Entrega', 'Lo que no se cumple'], hallazgos)}""")


def agente(d: Datos, cfg: dict, r: str) -> str:
    cuerpo = _pagina_agente(cfg, cfg.get("_rubricas", {}), {"equipos": len(d.rev_eq), "estudiantes": len(d.equipo_de)})
    return cuerpo.replace('href="rubricas/', f'href="{r}rubricas/')


def familias_ia(d: Datos) -> dict[str, dict[str, list[dict]]]:
    """Hallazgos por estudiante y familia: {login: {familia: [hallazgos]}} (evidencias de IA, señales de ritmo y ceremonias)."""
    from .checks import FAMILIA_DE

    salida: dict = defaultdict(lambda: defaultdict(list))
    for f in d.uso_ia:
        fam = FAMILIA_DE.get(f["tipo"], "directa" if f["nivel"] == "directa" else "masiva")
        salida[f["login"]][fam].append({"tipo": f["tipo"], "detalle": f["detalle"], "refs": f.get("refs") or ""})
    for login, filas in d.sen_lg.items():
        for f in filas:
            if FAMILIA_DE.get(f["tipo"]) == "ritmo":
                salida[login]["ritmo"].append({"tipo": f["tipo"], "detalle": f["detalle"], "refs": f.get("commits") or ""})
    for f in getattr(d, "ia_ceremonias", []):
        if f["autor"]:
            salida[f["autor"]]["estilo"].append({"tipo": "ceremonias", "detalle": f"{f['n']} registro(s) de ceremonias con estilo de texto generado.",
                                                 "refs": ""})
    return salida


def explicacion_ia() -> str:
    """Qué se busca al revisar el uso de IA, criterio por criterio (también va en los reportes)."""
    from .checks import CRITERIOS_IA, FAMILIAS_IA

    bloques = []
    for fam, (nombre, que) in FAMILIAS_IA.items():
        filas = [[f"<b>{E(n)}</b>", E(busca), f'<span class="mut" style="font-size:13px">{E(mide)}</span>']
                 for _t, f, n, busca, mide in CRITERIOS_IA if f == fam]
        bloques.append(f'<h3 style="margin-top:16px">{E(nombre)}</h3><p class="mut" style="font-size:14px">{E(que)}</p>'
                       + _tabla(["Criterio", "Qué se busca", "Cómo se mide"], filas))
    return "".join(bloques)


def uso_ia(d: Datos, r: str) -> str:
    if d.vacio:
        return _sin_datos(r, "Uso de inteligencia artificial")
    from .checks import FAMILIAS_IA

    fam = familias_ia(d)
    filas_ia, n_dir, n_ind = [], 0, 0
    totales = {k: 0 for k in FAMILIAS_IA}
    for login in sorted(d.equipo_de, key=lambda l: (d.equipo_de[l], l.lower())):
        propias = fam.get(login, {})
        for k in FAMILIAS_IA:
            totales[k] += bool(propias.get(k))
        n_dir += bool(propias.get("directa"))
        n_ind += bool(not propias.get("directa") and any(propias.get(k) for k in ("masiva", "estilo", "ritmo")))
        celdas = []
        for k in FAMILIAS_IA:
            xs = propias.get(k, [])
            if not xs:
                celdas.append('<span class="mut">—</span>')
                continue
            clase = "bad" if k == "directa" else "warn"
            celdas.append(f'<details><summary><span class="chip {clase}">{len(xs)}</span></summary><ul class="lst" style="font-size:13px">'
                          + "".join(f"<li>{E(x['detalle'])}</li>" for x in xs) + "</ul></details>")
        filas_ia.append([f'<a href="{r}estudiantes/{E(login)}">{E(login)}</a>', f'<a href="{r}equipos/{E(d.equipo_de[login])}">{E(corto(d.equipo_de[login]))}</a>']
                        + celdas)
    de_equipo = [f for f in d.uso_ia if f["login"] == "(equipo)"]
    filas_eq = [[E(f["equipo"]), "🔴 directa" if f["nivel"] == "directa" else "🟡 indirecta", E(f["detalle"]),
                 " ".join(_gh(f["repo"], x) for x in (f["refs"] or "").split(",")[:6] if x.strip())]
                for f in {(f["equipo"], f["detalle"]): f for f in de_equipo}.values()]
    dona = _dona([("Con evidencia directa", n_dir, "var(--bad)"), ("Solo indicios (masiva, estilo, ritmo)", n_ind, "var(--s2)"),
                  ("Sin evidencia ni indicios", len(d.equipo_de) - n_dir - n_ind, "var(--ok)")], str(len(d.equipo_de)), "estudiantes")
    tarjetas = "".join(f'<div class="card {k}"><div class="n">{totales[k]}</div><b>{E(n)}</b><p class="mut" style="font-size:13px;margin:4px 0 0">{E(q)}</p></div>'
                       for k, (n, q) in FAMILIAS_IA.items())
    return _hero("Transparencia en el proceso", "Uso de inteligencia artificial",
                 "Qué se busca, cómo se mide y qué se encontró en cada estudiante. Sirve para decidir qué preguntar en la sustentación.") + f"""
<div class="aviso"><b>Qué se está evaluando.</b> No se evalúa si el equipo usó IA (el curso puede permitirlo), sino <b>si el
trabajo entregado muestra el proceso de quien lo hizo</b>. Se buscan cuatro tipos de rastro: <b>evidencia directa</b> de una
herramienta, <b>subida masiva</b> de código o archivos sin historia, <b>estilo</b> de texto generado en commits, PR, historias y
ceremonias, y <b>ritmo</b> de trabajo concentrado antes del corte. <b>Límite:</b> ninguna revisión de GitHub puede asegurar que
<i>no</i> se usó IA (copiar desde un chat no deja rastro) ni probar que <i>sí</i> se usó a partir de indicios: los indicios dicen a
quién y sobre qué preguntar.</div>
<h2>Estudiantes con hallazgos, por tipo</h2><div class="fam">{tarjetas}</div>
<div class="g2" style="margin-top:14px"><div class="card"><h3>Resultado por estudiante</h3>{dona}</div>
<div class="card"><h3>Cómo leer la tabla</h3><p class="mut" style="font-size:14px">Cada columna es un tipo de rastro; el número es
cuántos hallazgos tiene el estudiante. Abra el número para ver el detalle y los commits. 🔴 la evidencia directa es un hecho
verificable; 🟡 los demás son indicios que deben conversarse con el estudiante. Los criterios exactos están al final de la página.</p></div></div>
<h2>Por estudiante</h2>{_tabla(['Estudiante', 'Equipo'] + [n for n, _ in FAMILIAS_IA.values()], filas_ia)}
<h2>A nivel de equipo</h2>{_tabla(['Equipo', 'Tipo', 'Detalle', 'Referencias'], filas_eq)}{ia_en_ceremonias(d, r)}
<h2>Criterios: qué se busca y cómo se mide</h2>{explicacion_ia()}
<div class="card" style="margin-top:14px"><h3>Criterios propuestos para una siguiente versión</h3><ul class="lst">
<li>Archivos que aparecen completos en un commit y nunca se vuelven a modificar.</li>
<li>Cambios bruscos de estilo de código entre entregas del mismo estudiante o entre integrantes.</li>
<li>Comentarios de código excesivamente explicativos y uniformes en todo el proyecto.</li>
<li>Contraste con la sustentación: registro del profesor sobre si el estudiante explica lo que subió.</li></ul></div>"""


def equipo(d: Datos, r: str, eq: str, acciones: str = "") -> str | None:
    if eq not in d.rev_eq:
        return None
    ia_cuenta = Datos.ia_cuenta
    filas = d.rev_eq[eq]
    repo = d.repo_de[eq]
    secciones = []
    for f in filas:
        ent = f["entrega"]
        crs = d.crit_eq.get((eq, ent), [])
        cr = [[E(c["criterio"]), f'{float(c["peso"]) * 100:.0f}%', f'<span class="chip t-{E(c["tipo"])}">{E(c["tipo"])}</span>',
               E(c["nivel"] or "—"), _chip_nota(c["puntaje"]) if c["puntaje"] is not None else '<span class="mut">profesor</span>',
               E(c["justificacion_ia"] or "")] for c in crs]
        grafica = _barras_h([(c["criterio"], c["puntaje"], "") for c in crs if c["puntaje"] is not None])
        fl = "".join(f"<li><b>{E(x['verificacion'])}:</b> {E(x['indicador'])}</li>" for x in d.fal_eq.get((eq, ent), []))
        secciones.append(f"""<h2>{E(f['entrega_nombre'])} <span class="mut" style="font-weight:400;font-size:14px">corte {f['hasta']} · pre-nota</span>
{_chip_nota(f['pre_nota'])} <span class="mut" style="font-weight:400;font-size:14px">({float(f['peso_cubierto']) * 100:.0f}% del peso) ·
<a href="{r}rubricas/{E(ent)}">rúbrica</a></span></h2>
<div class="card" style="margin-bottom:12px">{grafica}</div>
{_tabla(['Criterio', 'Peso', 'Tipo', 'Nivel', 'Puntaje', 'Justificación (IA)'], cr)}
<details style="margin-top:10px"><summary>Indicadores que no se cumplen ({len(d.fal_eq.get((eq, ent), []))})</summary><ul class="lst">{fl}</ul></details>""")
    ultima = filas[-1]["entrega"]
    miembros = [a for a in d.ap_eq.get(eq, []) if a["entrega"] == ultima]
    integrantes = [[f'<a href="{r}estudiantes/{E(a["login"])}">{E(a["login"])}</a>', a["commits"],
                    f'{a["semanas_activas"]}/{a["semanas_equipo"]}', a["issues_cerradas"], a["prs"], a["revisiones"],
                    _num(a["lineas"]), f'<b>{a["factor_sugerido"]}</b>'] for a in miembros]
    por_sem = defaultdict(int)
    for s in d.sem_eq.get(eq, []):
        por_sem[str(s["semana"])] += s["commits"]
    di, ii = ia_cuenta(d.ia_eq.get(eq, []))
    ia_items = "".join(f"<li>{'🔴' if x['nivel'] == 'directa' else '🟡'} <b>{E(x['login'])}</b>: {E(x['detalle'])}</li>"
                       for x in {(x['login'], x['detalle']): x for x in d.ia_eq.get(eq, [])}.values())
    sn = "".join(f"<li><b>{E(x['login'])}</b>: {E(x['detalle'])}</li>" for x in {(x['login'], x['detalle']): x for x in d.sen_eq.get(eq, [])}.values())
    act = d.actividad.get(eq, {})
    dona = _dona([(a["login"], float(a["commits"] or 0), SERIES[k % len(SERIES)]) for k, a in enumerate(miembros)],
                 _num(sum(int(a["commits"] or 0) for a in miembros)), "commits")
    revisada = d.revisada.get(eq)
    ag = d.agil.get(eq)
    tarjeta_agil = ""
    if ag:
        comp = " · ".join(f"{n} {float(ag[k] or 0) * 100:.0f}%" for k, n in
                          (("planning", "Planning"), ("dailies", "Dailies"), ("review", "Review"), ("retro", "Retro"), ("continuidad", "Continuidad")))
        tarjeta_agil = (f'<div class="card" style="margin-top:14px"><div class="fila"><h3>Metodología ágil</h3>'
                        f'<a class="btn peq sec" href="{r}agil/{E(eq)}">Ver sprints y ceremonias</a></div>'
                        f'<p style="margin:4px 0">{_agil_corto(ag, r, eq)} <span class="chip neu">calidad media {ag["calidad_media"] or 0}</span></p>'
                        f'<p class="mut" style="font-size:13px;margin:0">{comp}'
                        + (f' · <b>días hábiles sin sprint:</b> {E(ag["huecos"])}' if ag.get("huecos") else "") + "</p></div>")
    return (barra_equipo(r, eq, sorted(d.rev_eq), "resumen", repo, acciones)
            + _hero(f'Equipo · <a href="https://github.com/{E(repo)}" style="color:inherit">{E(repo)}</a>', E(eq),
                    f"Última revisión: {revisada:%d/%m/%Y %H:%M}." if revisada else "")
            + _kpis([(_chip_nota(filas[-1]["pre_nota"]), f"pre-nota · {filas[-1]['entrega_nombre']}"),
                     (chip_pct(ag["cumplimiento"]) if ag else "—", "cumplimiento ágil"),
                     (str(filas[0]["integrantes"]), "integrantes"), (_num(act.get("commits")), "commits"),
                     (f'{act.get("conv") or 0:.0f}%', "commits convencionales"), (f'{act.get("ref") or 0:.0f}%', "commits con issue")])
            + tarjeta_agil
            + f"""<div class="g2" style="margin-top:14px"><div class="card"><h3>Reparto de commits</h3>{dona}</div>
<div class="card"><h3>Commits por semana</h3>{_barras(sorted(por_sem.items()))}</div></div>
<h2>Integrantes</h2>{_tabla(['Estudiante', 'Commits', 'Semanas', 'Issues cerradas', 'PRs', 'Revisiones', 'Líneas', 'Factor sugerido'], integrantes, {1, 3, 4, 5, 6, 7})}
<h2>Calidad del código (Sonar del equipo)</h2>{_tabla(ENC_SONAR, [_fila_sonar(d.sonar_eq[eq])]) if eq in d.sonar_eq else '<p class="mut">El equipo no tiene Sonar configurado o el agente no pudo leer sus resultados.</p>'}
<h2>Sonar interno (perfil común del curso)</h2>{(_tabla(ENC_INTERNO, [_fila_interno(d.sonar_int[eq], r)])
 + (f'<iframe class="tablero" style="min-height:900px;margin-top:12px" src="{r}sonar/dashboard?id={E(d.sonar_int[eq]["clave"])}" title="SonarQube" loading="lazy"></iframe>'
    if d.sonar_int[eq].get("clave") else "")) if eq in d.sonar_int else '<p class="mut">Sin análisis interno todavía.</p>'}
<div class="g2" style="margin-top:6px"><div><h2>Uso de IA {_chip_ia(di, ii)}</h2><ul class="lst">{ia_items or '<li class="mut">Sin señales.</li>'}</ul></div>
<div><h2>Señales de proceso</h2><ul class="lst">{sn or '<li class="mut">Ninguna.</li>'}</ul></div></div>
{''.join(secciones)}""")


def estudiante(d: Datos, r: str, login: str) -> str | None:
    if login not in d.equipo_de:
        return None
    eq = d.equipo_de[login]
    repo = d.repo_de[eq]
    rec = d.rec_lg.get(login, [])
    filas_rec = [[E(x["entrega_nombre"]), f'{x["hasta"]:%d/%m/%Y}', f'{x["dia"]:%d/%m/%Y}', x["commits"], f'{x["semanas_activas"]}/{x["semanas_equipo"]}',
                  x["issues_cerradas"], x["prs"], x["revisiones"], _num(x["lineas"]), x["indice_aporte"], f'<b>{x["factor_sugerido"]}</b>'] for x in rec]
    propias = d.ia_lg.get(login, [])
    di, ii = Datos.ia_cuenta(propias)
    ia_items = "".join(
        f"<li>{'🔴' if x['nivel'] == 'directa' else '🟡'} {E(x['detalle'])}<br>"
        + " ".join(_gh(repo, y) for y in (x["refs"] or "").split(",")[:8] if y.strip()) + "</li>"
        for x in {(x['nivel'], x['detalle']): x for x in propias}.values())
    sn = "".join(f"<li>{E(x['detalle'])}</li>" for x in {x['detalle']: x for x in d.sen_lg.get(login, [])}.values())
    pq = defaultdict(list)
    for p in d.preg_lg.get(login, []):
        pq[p["entrega"]].append(p["pregunta"])
    preguntas_html = "".join(f"<h3>{E(d.nombre_entrega.get(ent, ent))}</h3><ol>" + "".join(f"<li>{E(x)}</li>" for x in ps) + "</ol>" for ent, ps in sorted(pq.items()))
    ultimos = [[f'{str(c["fecha"])[:10]}', _gh(repo, c["sha"][:7]), E((c["mensaje"] or "")[:110]), c["adiciones"] or 0]
               for c in sorted(d.top_lg.get(login, []), key=lambda c: str(c["fecha"]), reverse=True)]
    u = rec[-1] if rec else {}
    return (_hero(f'Estudiante · equipo <a href="{r}equipos/{E(eq)}">{E(eq)}</a>', E(login),
                  f'<a href="https://github.com/{E(login)}">perfil en GitHub</a>')
            + _kpis([(str(u.get("commits", 0)), "commits"), (f'{u.get("semanas_activas", 0)}/{u.get("semanas_equipo", 0)}', "semanas activas"),
                     (str(u.get("issues_cerradas", 0)), "issues cerradas"), (str(u.get("prs", 0)), "PR"),
                     (str(u.get("factor_sugerido", "—")), "factor sugerido")])
            + f"""<div class="g2" style="margin-top:14px"><div class="card"><h3>Commits por semana</h3>
{_barras([(str(s['semana']), s['commits']) for s in d.sem_lg.get(login, []) if s['equipo'] == eq])}</div>
<div class="card"><h3>Uso de IA {_chip_ia(di, ii)}</h3><ul class="lst">{ia_items or '<li class="mut">Sin evidencia directa ni señales indirectas.</li>'}</ul>
<h3 style="margin-top:14px">Señales de proceso</h3><ul class="lst">{sn or '<li class="mut">Ninguna.</li>'}</ul></div></div>
<h2>Récord por entrega</h2><p class="mut">Una fila por entrega y por día de revisión: así se ve la evolución.</p>
{_tabla(['Entrega', 'Corte', 'Revisado', 'Commits', 'Semanas', 'Issues cerradas', 'PRs', 'Revisiones', 'Líneas', 'Índice', 'Factor'], filas_rec, {3, 5, 6, 7, 8, 9, 10})}
<h2>Preguntas para la sustentación</h2><div class="card">{preguntas_html or '<p class="mut">Sin preguntas generadas.</p>'}</div>
<h2>Últimos commits</h2>{_tabla(['Fecha', 'Commit', 'Mensaje', 'Líneas'], ultimos, {3})}""")


def estudiantes(d: Datos, r: str) -> str:
    if d.vacio:
        return _sin_datos(r, "Estudiantes")
    filas = []
    for login, eq in sorted(d.equipo_de.items(), key=lambda kv: (kv[1], kv[0].lower())):
        rec = d.rec_lg.get(login, [])
        u = rec[-1] if rec else {}
        di, ii = Datos.ia_cuenta(d.ia_lg.get(login, []))
        filas.append([f'<a href="{r}estudiantes/{E(login)}">{E(login)}</a>', f'<a href="{r}equipos/{E(eq)}">{E(eq)}</a>',
                      u.get("commits", 0), f'{u.get("semanas_activas", 0)}/{u.get("semanas_equipo", 0)}',
                      u.get("issues_cerradas", 0), f'<b>{u.get("factor_sugerido", "—")}</b>', _chip_ia(di, ii)])
    return (_hero("Récord individual", "Estudiantes",
                  f"{len(d.equipo_de)} estudiantes en {len(d.rev_eq)} equipos. Abra un estudiante para ver su récord y las preguntas de sustentación.")
            + _tabla(["Estudiante", "Equipo", "Commits", "Semanas", "Issues cerradas", "Factor sugerido", "Uso de IA"], filas, {2, 4}))


def equipos(d: Datos, r: str) -> str:
    """Índice de equipos: una fila por equipo con todas las dimensiones, para comparar y entrar a cada uno."""
    if d.vacio:
        return _sin_datos(r, "Equipos")
    filas = []
    for eq in sorted(d.rev_eq):
        rv = d.rev_eq[eq]
        actual = next((f for f in rv if f["entrega"] == d.ent_actual), rv[-1])
        act = d.actividad.get(eq, {})
        di, ii = Datos.ia_cuenta(d.ia_eq.get(eq, []))
        revisada = d.revisada.get(eq)
        filas.append([f'<a href="{r}equipos/{E(eq)}"><b>{E(eq)}</b></a>', _chip_nota(actual["pre_nota"]),
                      _agil_corto(d.agil.get(eq), r, eq), _sonar_corto(d.sonar_int.get(eq), r),
                      _chip_qg((d.sonar_eq.get(eq) or {}).get("quality_gate")), _chip_ia(di, ii),
                      f'{_num(act.get("commits"))} · último {str(act.get("ultimo") or "")[:10]}',
                      f"{revisada:%d/%m %H:%M}" if revisada else "—"])
    return (_hero(f"{len(d.rev_eq)} equipos", "Equipos",
                  "Todas las dimensiones de cada equipo en una fila. Abra un equipo para ver su rúbrica, integrantes, Sonar y metodología ágil.",
                  f'<a class="btn" href="{r}revisiones">Revisar ahora</a>')
            + _tabla(["Equipo", f"Pre-nota · {dict(d.entregas).get(d.ent_actual, '')}", "Ágil", "Sonar interno", "Sonar del equipo",
                      "Uso de IA (GitHub)", "Commits", "Revisado"], filas))


def calidad(d: Datos, r: str) -> str:
    """Comparación de Sonar: el análisis interno del curso frente al Sonar que configuró cada equipo."""
    eqs = sorted(d.rev_eq)
    interno = (_tabla(["Equipo"] + ENC_INTERNO, [_fila_interno(d.sonar_int[eq], r, f'<a href="{r}equipos/{E(eq)}">{E(eq)}</a>')
                                                 for eq in eqs if eq in d.sonar_int])
               if d.sonar_int else f'<p class="mut">Aún no hay análisis internos. Pídalos en <a href="{r}revisiones">Revisiones</a> con «Sonar interno».</p>')
    propio = _tabla(["Equipo"] + ENC_SONAR, [_fila_sonar(d.sonar_eq[eq], f'<a href="{r}equipos/{E(eq)}">{E(eq)}</a>') for eq in eqs if eq in d.sonar_eq])
    return (f"""<h2>Sonar interno (perfil común del curso)</h2><p class="mut">El agente analiza cada equipo en el commit de la fecha de
corte con las mismas reglas para todos. *Sin compilar ni ejecutar pruebas: no mide cobertura. Abra «perfil del curso» para ver los problemas.</p>{interno}
<h2>Sonar del equipo (su pipeline)</h2><p class="mut">Lo que cada equipo configuró en SonarCloud. Compárelo con el interno: si su análisis
cubre menos código o reglas más suaves, la diferencia aparece aquí.</p>{propio}""")


def ia_en_ceremonias(d: Datos, r: str) -> str:
    """Cruce con la pestaña Ágil: textos de ceremonias que suenan generados."""
    if not d.agil:
        return ""
    filas = [[f'<a href="{r}agil/{E(eq)}">{E(eq)}</a>', f'<b>{a.get("ia_llm_altos") or 0}</b>',
              f'{float(a["ia_llm_media"]) * 100:.0f}%' if a.get("ia_llm_media") is not None else "—",
              f'<a class="btn peq sec" href="{r}agil/{E(eq)}?orden=ia">Ver los más sospechosos</a>']
             for eq, a in sorted(d.agil.items())]
    return ("<h2>En las ceremonias ágiles</h2><p class='mut'>Plannings, dailies, reviews y retrospectivas cuyo texto suena generado "
            "(juicio de la IA ≥ 70%). Es un indicio para preguntar, no una prueba.</p>"
            + _tabla(["Equipo", "Registros con indicio fuerte", "Media", ""], filas))


def _agrupar(filas: list[dict], claves: tuple) -> dict:
    salida: dict = defaultdict(list)
    for f in filas:
        k = f[claves[0]] if len(claves) == 1 else tuple(f[c] for c in claves)
        salida[k].append(f)
    return dict(salida)
