"""Asignaturas, su configuración y sus rúbricas, guardadas en PostgreSQL (esquema `portal`).

Cada asignatura (FIS, Bases de Datos…) tiene su propia configuración (`curso:<id>`) y sus rúbricas
(`rubrica:<id>:<entrega>`); la lista está en la clave `asignaturas`. La primera vez se siembran desde
`config/*.yaml` y `rubrics/`; desde ese momento el profesor las administra en el portal y cada cambio
queda en `portal.config_historial`. Sin base de datos (uso local), se leen los YAML.
"""
from __future__ import annotations

import copy
import json
import os

import yaml

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TIPOS = ("auto", "asistido", "humano")

DDL = """
CREATE SCHEMA IF NOT EXISTS portal;
CREATE TABLE IF NOT EXISTS portal.usuarios (
    login text PRIMARY KEY, nombre text NOT NULL, clave text NOT NULL, rol text NOT NULL DEFAULT 'colega',
    activo boolean NOT NULL DEFAULT true, creado timestamptz NOT NULL DEFAULT now(), ultimo_ingreso timestamptz,
    version int NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS portal.auditoria (
    id bigserial PRIMARY KEY, fecha timestamptz NOT NULL DEFAULT now(), usuario text, evento text NOT NULL,
    detalle text, origen text
);
CREATE TABLE IF NOT EXISTS portal.config (
    clave text PRIMARY KEY, valor jsonb NOT NULL, actualizado timestamptz NOT NULL DEFAULT now(), por text
);
CREATE TABLE IF NOT EXISTS portal.config_historial (
    id bigserial PRIMARY KEY, clave text NOT NULL, valor jsonb NOT NULL, fecha timestamptz NOT NULL DEFAULT now(), por text
);
CREATE TABLE IF NOT EXISTS portal.solicitudes (
    id bigserial PRIMARY KEY, creada timestamptz NOT NULL DEFAULT now(), usuario text NOT NULL,
    origen text NOT NULL DEFAULT 'manual', alcance text NOT NULL, entrega text NOT NULL, con_ia boolean NOT NULL,
    estado text NOT NULL DEFAULT 'pendiente', inicio timestamptz, fin timestamptz, codigo int,
    cancelar boolean NOT NULL DEFAULT false, log text NOT NULL DEFAULT ''
);
ALTER TABLE portal.solicitudes ADD COLUMN IF NOT EXISTS sonar_interno boolean NOT NULL DEFAULT false;
ALTER TABLE portal.solicitudes ADD COLUMN IF NOT EXISTS asignatura text NOT NULL DEFAULT 'fis';
CREATE INDEX IF NOT EXISTS solicitudes_estado ON portal.solicitudes (estado, id);
"""


def asegurar_esquema(con) -> None:
    """Crea las tablas del agente (fis.*) y del portal (portal.*). Seguro con varios procesos a la vez."""
    from .store import DDL as DDL_FIS

    with con.cursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(424242)")
        cur.execute(DDL_FIS)
        cur.execute(DDL)
    con.commit()


def _yaml(ruta: str) -> dict:
    with open(ruta if os.path.isabs(ruta) else os.path.join(RAIZ, ruta), encoding="utf-8") as f:
        return yaml.safe_load(f)


ASIGNATURA_DEFECTO = "fis"


def desde_yaml(ruta: str = "config/course.yaml") -> dict:
    cfg = _yaml(ruta)
    cfg.setdefault("id", ASIGNATURA_DEFECTO)
    cfg["_rubricas"] = {k: _yaml(v["rubrica"]) for k, v in cfg.get("entregas", {}).items()}
    for k, v in cfg["entregas"].items():
        v["rubrica"] = k
    return cfg


def semillas() -> dict[str, dict]:
    """Asignaturas definidas en config/*.yaml (cada archivo con `id`). FIS primero."""
    salida = {}
    carpeta = os.path.join(RAIZ, "config")
    for nombre in sorted(os.listdir(carpeta), key=lambda n: (n != "course.yaml", n)):
        if nombre.endswith((".yaml", ".yml")):
            cfg = desde_yaml(os.path.join("config", nombre))
            if cfg.get("entregas"):
                salida.setdefault(cfg["id"], cfg)
    return salida


def cargar(dsn: str | None, ruta: str = "config/course.yaml", asignatura: str | None = None) -> dict:
    """Configuración vigente de una asignatura, con sus rúbricas en cfg['_rubricas'][entrega]."""
    if not dsn:
        if asignatura and asignatura != ASIGNATURA_DEFECTO:
            return semillas()[asignatura]
        return desde_yaml(ruta)
    import psycopg

    with psycopg.connect(dsn) as con:
        asegurar_esquema(con)
        return cargar_con(con, asignatura)


def _filas(con) -> dict:
    from psycopg.rows import tuple_row

    # Filas como tuplas aunque la conexión use otro row_factory (el portal usa dict_row).
    with con.cursor(row_factory=tuple_row) as cur:
        cur.execute("SELECT clave, valor FROM portal.config")
        return dict(cur.fetchall())


def preparar(con) -> dict:
    """Siembra o migra la configuración a varias asignaturas. Devuelve las filas de portal.config.

    - Base vacía: siembra todas las asignaturas de config/*.yaml.
    - Base de la versión de una sola asignatura (claves `curso` y `rubrica:<entrega>`): esa configuración
      pasa a ser la asignatura `fis` (las claves viejas se conservan) y se siembran las demás.
    """
    filas = _filas(con)
    if "asignaturas" in filas:
        return filas
    with con.cursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(424245)")
    filas = _filas(con)
    if "asignaturas" in filas:
        con.commit()
        return filas
    lista = []
    if "curso" in filas:
        viejo = dict(filas["curso"], id=ASIGNATURA_DEFECTO)
        guardar(con, f"curso:{ASIGNATURA_DEFECTO}", viejo, "migración", commit=False)
        for k, v in filas.items():
            if k.startswith("rubrica:") and k.count(":") == 1:
                guardar(con, f"rubrica:{ASIGNATURA_DEFECTO}:{k[len('rubrica:'):]}", v, "migración", commit=False)
        lista.append({"id": ASIGNATURA_DEFECTO, "nombre": viejo.get("curso", "FIS"), "sigla": viejo.get("sigla", "FIS")})
    for aid, cfg in semillas().items():
        if any(a["id"] == aid for a in lista):
            continue
        guardar(con, f"curso:{aid}", sin_rubricas(cfg), "siembra", commit=False)
        for k, r in cfg["_rubricas"].items():
            guardar(con, f"rubrica:{aid}:{k}", r, "siembra", commit=False)
        lista.append({"id": aid, "nombre": cfg.get("curso", aid), "sigla": cfg.get("sigla", aid.upper())})
    guardar(con, "asignaturas", {"lista": lista}, "siembra", commit=False)
    con.commit()
    return _filas(con)


def asignaturas_con(con) -> list[dict]:
    """[{id, nombre, sigla}] en el orden en que se crearon."""
    return preparar(con)["asignaturas"]["lista"]


def cargar_con(con, asignatura: str | None = None, ruta: str | None = None) -> dict:
    filas = preparar(con)
    lista = filas["asignaturas"]["lista"]
    ids = [a["id"] for a in lista]
    aid = asignatura if asignatura in ids else (ids[0] if ids else ASIGNATURA_DEFECTO)
    cfg = copy.deepcopy(filas.get(f"curso:{aid}") or {})
    cfg["id"] = aid
    prefijo = f"rubrica:{aid}:"
    cfg["_rubricas"] = {k[len(prefijo):]: v for k, v in filas.items() if k.startswith(prefijo)}
    return cfg


def guardar(con, clave: str, valor: dict, por: str, commit: bool = True) -> None:
    datos = json.dumps(valor, ensure_ascii=False)
    with con.cursor() as cur:
        cur.execute("""INSERT INTO portal.config (clave, valor, por) VALUES (%s, %s::jsonb, %s)
                       ON CONFLICT (clave) DO UPDATE SET valor = EXCLUDED.valor, actualizado = now(), por = EXCLUDED.por""",
                    (clave, datos, por))
        cur.execute("INSERT INTO portal.config_historial (clave, valor, por) VALUES (%s, %s::jsonb, %s)", (clave, datos, por))
    if commit:
        con.commit()


def borrar(con, clave: str, por: str) -> None:
    with con.cursor() as cur:
        cur.execute("INSERT INTO portal.config_historial (clave, valor, por) SELECT clave, valor, %s FROM portal.config WHERE clave = %s",
                    (f"{por} (borrada)", clave))
        cur.execute("DELETE FROM portal.config WHERE clave = %s", (clave,))
    con.commit()


def guardar_curso(con, cfg: dict, por: str) -> None:
    guardar(con, f"curso:{cfg['id']}", sin_rubricas(cfg), por)


def guardar_rubrica(con, asignatura: str, entrega: str, rubrica: dict, por: str) -> None:
    guardar(con, f"rubrica:{asignatura}:{entrega}", rubrica, por)


def rubrica_base(entrega: str, nombre: str) -> dict:
    """Rúbrica mínima para una entrega nueva: el profesor la completa en el portal."""
    return {"entrega": entrega, "nombre": nombre,
            "evaluacion": {"que_se_evalua": ["Describa aquí qué se revisa del repositorio en esta entrega."]},
            "criterios": [{"id": "organizacion_repositorio", "nombre": "Organización del repositorio", "peso": 0.2, "tipo": "auto",
                           "checks": ["estructura", "readme", "conventional_commits"], "conceptos": [],
                           "niveles": [{"nombre": "Excelente", "rango": [4.0, 5.0], "descripcion": "Cumple la estructura y las convenciones."},
                                       {"nombre": "Deficiente", "rango": [1.0, 3.9], "descripcion": "Estructura incompleta o convenciones sin seguir."}]}]}


def ventana(cfg: dict, entrega: str) -> tuple[str | None, str]:
    """(desde, hasta) del período que evalúa una entrega.

    `evaluacion.desde` de la rúbrica puede ser una fecha, `corte_anterior` (el día siguiente al corte de la
    entrega anterior) o faltar (None: se mira toda la historia, como en la primera versión del agente).
    `hasta` es la fecha de corte de la entrega.
    """
    import datetime as dt

    hasta = str(cfg["entregas"][entrega]["fecha"])
    desde = str(((cfg.get("_rubricas", {}).get(entrega) or {}).get("evaluacion") or {}).get("desde") or "")
    if desde != "corte_anterior":
        return desde or None, hasta
    previas = sorted(str(v["fecha"]) for v in cfg["entregas"].values() if str(v["fecha"]) < hasta)
    if not previas:
        return None, hasta
    return (dt.date.fromisoformat(previas[-1]) + dt.timedelta(days=1)).isoformat(), hasta


def validar_rubrica(r: dict, clave: str) -> list[str]:
    from .checks import CHECKS

    errores = []
    if not isinstance(r, dict):
        return ["La rúbrica debe ser un objeto YAML."]
    if r.get("entrega") != clave:
        errores.append(f"El campo `entrega` debe ser `{clave}`.")
    if not r.get("nombre"):
        errores.append("Falta `nombre`.")
    criterios = r.get("criterios")
    if not isinstance(criterios, list) or not criterios:
        return errores + ["`criterios` debe ser una lista con al menos un criterio."]
    ids, total = set(), 0.0
    for i, c in enumerate(criterios, 1):
        if not isinstance(c, dict):
            errores.append(f"Criterio {i}: debe ser un objeto.")
            continue
        for campo in ("id", "nombre", "peso", "tipo", "checks", "niveles"):
            if campo not in c:
                errores.append(f"Criterio {i}: falta `{campo}`.")
        if c.get("id") in ids:
            errores.append(f"Criterio {i}: id repetido `{c.get('id')}`.")
        ids.add(c.get("id"))
        try:
            peso = float(c.get("peso", 0))
            if not 0 <= peso <= 1:
                raise ValueError
            total += peso
        except (TypeError, ValueError):
            errores.append(f"Criterio {i}: `peso` debe ser un número entre 0 y 1.")
        if c.get("tipo") not in TIPOS:
            errores.append(f"Criterio {i}: `tipo` debe ser uno de {', '.join(TIPOS)}.")
        desconocidas = [x for x in c.get("checks") or [] if x not in CHECKS]
        if desconocidas:
            errores.append(f"Criterio {i}: verificaciones desconocidas: {', '.join(desconocidas)}.")
        for n in c.get("niveles") or []:
            rango = n.get("rango") if isinstance(n, dict) else None
            if not (isinstance(rango, list) and len(rango) == 2 and all(isinstance(x, (int, float)) for x in rango)):
                errores.append(f"Criterio {i}: cada nivel necesita `nombre`, `rango: [min, max]` y `descripcion`.")
                break
    if total > 1.0001:
        errores.append(f"Los pesos suman {total:.2f}; no pueden superar 1.")
    errores += validar_evaluacion(r.get("evaluacion"))
    return errores


def validar_evaluacion(ev) -> list[str]:
    """Sección opcional `evaluacion`: período (desde) y alcance (ramas, rutas, qué se evalúa)."""
    import datetime as dt

    if ev is None:
        return []
    if not isinstance(ev, dict):
        return ["`evaluacion` debe ser un objeto con desde, ramas, rutas y que_se_evalua."]
    errores = []
    if ev.get("desde") and ev["desde"] != "corte_anterior":
        try:
            dt.date.fromisoformat(str(ev["desde"]))
        except ValueError:
            errores.append("`evaluacion.desde` debe ser una fecha AAAA-MM-DD o `corte_anterior`.")
    for campo in ("ramas", "rutas", "que_se_evalua"):
        v = ev.get(campo)
        if v is not None and not (isinstance(v, list) and all(isinstance(x, str) and x.strip() for x in v)):
            errores.append(f"`evaluacion.{campo}` debe ser una lista de textos.")
    desconocidos = set(ev) - {"desde", "ramas", "rutas", "que_se_evalua"}
    if desconocidos:
        errores.append(f"`evaluacion` no admite: {', '.join(sorted(desconocidos))}.")
    return errores


def validar_curso(cfg: dict) -> list[str]:
    errores = []
    for campo in ("org", "curso", "periodo", "repo_prefijo", "entregas"):
        if not cfg.get(campo):
            errores.append(f"Falta `{campo}`.")
    import datetime as dt

    for k, v in (cfg.get("entregas") or {}).items():
        try:
            dt.date.fromisoformat(str(v.get("fecha")))
        except (ValueError, AttributeError):
            errores.append(f"Entrega {k}: `fecha` debe ser AAAA-MM-DD.")
    return errores


def sin_rubricas(cfg: dict) -> dict:
    return {k: copy.deepcopy(v) for k, v in cfg.items() if k != "_rubricas"}


def validar_id(aid: str) -> bool:
    import re

    return bool(re.fullmatch(r"[a-z][a-z0-9_]{1,23}", aid or ""))
