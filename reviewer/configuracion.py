"""Configuración del curso y rúbricas guardadas en PostgreSQL (esquema `portal`).

La primera vez se siembran desde `config/course.yaml` y `rubrics/*.yaml`; desde ese momento el
profesor las administra en el portal y cada cambio queda en `portal.config_historial`.
Sin base de datos (uso local), se leen los YAML como antes.
"""
from __future__ import annotations

import copy
import json
import os
import re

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
CREATE TABLE IF NOT EXISTS portal.captchas_usados (pase text PRIMARY KEY, usado timestamptz NOT NULL DEFAULT now());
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
CREATE INDEX IF NOT EXISTS solicitudes_estado ON portal.solicitudes (estado, id);

-- Grupos de cada período. Un estudiante está en un solo grupo por período.
CREATE SCHEMA IF NOT EXISTS sim;
CREATE TABLE IF NOT EXISTS sim.equipos (
    id serial PRIMARY KEY, periodo text NOT NULL, clase text NOT NULL, codigo text NOT NULL, nombre text NOT NULL DEFAULT '',
    repo text NOT NULL, sistema text NOT NULL DEFAULT '', activo boolean NOT NULL DEFAULT true,
    creado timestamptz NOT NULL DEFAULT now(), UNIQUE (periodo, clase, codigo), UNIQUE (id, periodo)
);
CREATE UNIQUE INDEX IF NOT EXISTS equipos_repo ON sim.equipos (lower(repo));
CREATE TABLE IF NOT EXISTS sim.integrantes (
    equipo_id int NOT NULL, periodo text NOT NULL, login text NOT NULL REFERENCES portal.usuarios(login),
    github text, rol text NOT NULL, PRIMARY KEY (periodo, login),
    FOREIGN KEY (equipo_id, periodo) REFERENCES sim.equipos (id, periodo)
);
CREATE UNIQUE INDEX IF NOT EXISTS integrantes_github ON sim.integrantes (periodo, lower(github));

-- Caso del simulador. Solo se edita en borrador; en cada período hay a lo sumo uno publicado.
CREATE TABLE IF NOT EXISTS sim.casos (
    id serial PRIMARY KEY, periodo text NOT NULL, version int NOT NULL,
    estado text NOT NULL DEFAULT 'borrador' CHECK (estado IN ('borrador', 'publicado', 'archivado')),
    contenido jsonb NOT NULL, nota text NOT NULL DEFAULT '', creado timestamptz NOT NULL DEFAULT now(), creado_por text NOT NULL,
    editado timestamptz NOT NULL DEFAULT now(), publicado timestamptz, UNIQUE (periodo, version)
);
CREATE UNIQUE INDEX IF NOT EXISTS casos_publicado ON sim.casos (periodo) WHERE estado = 'publicado';

-- Entrevistas con los clientes simulados. `cierre` es el fin real: se corre si falla el proveedor de IA.
CREATE TABLE IF NOT EXISTS sim.citas (
    id serial PRIMARY KEY, equipo_id int NOT NULL REFERENCES sim.equipos (id), periodo text NOT NULL, sistema text NOT NULL,
    cliente text NOT NULL, modulo text NOT NULL DEFAULT '', inicio timestamptz NOT NULL, fin timestamptz NOT NULL, cierre timestamptz NOT NULL,
    objetivo text NOT NULL, preguntas jsonb NOT NULL, creada timestamptz NOT NULL DEFAULT now(), creada_por text NOT NULL,
    cancelada timestamptz, abierta timestamptz, cerrada timestamptz, ocupada timestamptz, devuelta boolean NOT NULL DEFAULT false,
    CHECK (inicio < fin AND fin <= cierre)
);
CREATE UNIQUE INDEX IF NOT EXISTS citas_franja ON sim.citas (periodo, cliente, inicio) WHERE cancelada IS NULL;
CREATE INDEX IF NOT EXISTS citas_equipo ON sim.citas (equipo_id);
CREATE TABLE IF NOT EXISTS sim.asistencias (
    cita_id int NOT NULL REFERENCES sim.citas (id), login text NOT NULL, hora timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (cita_id, login)
);
CREATE TABLE IF NOT EXISTS sim.mensajes (
    id bigserial PRIMARY KEY, cita_id int NOT NULL REFERENCES sim.citas (id), de text NOT NULL CHECK (de IN ('equipo', 'cliente')),
    login text, texto text NOT NULL, hora timestamptz NOT NULL DEFAULT now(), clase text NOT NULL DEFAULT '',
    estado text NOT NULL DEFAULT 'listo' CHECK (estado IN ('pendiente', 'listo', 'fallido'))
);
CREATE INDEX IF NOT EXISTS mensajes_cita ON sim.mensajes (cita_id, id);
CREATE TABLE IF NOT EXISTS sim.hechos_obtenidos (
    cita_id int NOT NULL REFERENCES sim.citas (id), hecho text NOT NULL, nivel text NOT NULL CHECK (nivel IN ('mencionado', 'obtenido')),
    mensaje_id bigint NOT NULL REFERENCES sim.mensajes (id), PRIMARY KEY (cita_id, hecho, nivel)
);

-- Acta que escribe el equipo. Una versión entregada no cambia: corregirla crea otra.
-- `cotejo` tiene una entrada por requisito, en el mismo orden (ver comprension.py).
CREATE TABLE IF NOT EXISTS sim.actas (
    id serial PRIMARY KEY, cita_id int NOT NULL REFERENCES sim.citas (id), version int NOT NULL, contenido jsonb NOT NULL,
    rev int NOT NULL DEFAULT 1, guardada timestamptz NOT NULL DEFAULT now(), guardada_por text NOT NULL,
    entregada timestamptz, entregada_por text, tarde boolean NOT NULL DEFAULT false, reabierta boolean NOT NULL DEFAULT false,
    cotejo jsonb, cotejo_estado text NOT NULL DEFAULT '' CHECK (cotejo_estado IN ('', 'pendiente', 'en_curso', 'listo', 'fallido')),
    cotejo_desde timestamptz, intentos int NOT NULL DEFAULT 0, UNIQUE (cita_id, version)
);
-- Historias de usuario del repo del equipo y los hechos del caso que recogen.
CREATE TABLE IF NOT EXISTS sim.historias (
    equipo_id int NOT NULL REFERENCES sim.equipos (id), numero int NOT NULL, titulo text NOT NULL, estado text NOT NULL, huella text NOT NULL,
    hechos jsonb NOT NULL, nota text NOT NULL DEFAULT '', por text NOT NULL, revisada timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (equipo_id, numero)
);

-- Entorno de pruebas del profesor: conversaciones con el agente que no cuentan para ningún equipo.
CREATE TABLE IF NOT EXISTS sim.pruebas (
    id serial PRIMARY KEY, caso_id int NOT NULL REFERENCES sim.casos (id) ON DELETE CASCADE, sistema text NOT NULL, cliente text NOT NULL,
    login text NOT NULL, creada timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS sim.pruebas_turnos (
    id serial PRIMARY KEY, prueba_id int NOT NULL REFERENCES sim.pruebas (id) ON DELETE CASCADE, pregunta text NOT NULL,
    respuesta text NOT NULL DEFAULT '', clase text NOT NULL DEFAULT '', hechos jsonb NOT NULL DEFAULT '[]', traza jsonb NOT NULL DEFAULT '[]',
    error text NOT NULL DEFAULT '', hora timestamptz NOT NULL DEFAULT now()
);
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


def desde_yaml(ruta: str = "config/course.yaml") -> dict:
    cfg = _yaml(ruta)
    cfg["_rubricas"] = {k: _yaml(v["rubrica"]) for k, v in cfg.get("entregas", {}).items()}
    for k, v in cfg["entregas"].items():
        v["rubrica"] = k
    return cfg


def cargar(dsn: str | None, ruta: str = "config/course.yaml") -> dict:
    """Configuración vigente con sus rúbricas en cfg['_rubricas'][entrega]."""
    if not dsn:
        return desde_yaml(ruta)
    import psycopg

    with psycopg.connect(dsn) as con:
        asegurar_esquema(con)
        return cargar_con(con, ruta)


def _filas(con, sql: str, *args) -> list[tuple]:
    """Filas como tuplas, aunque la conexión (la del portal) las entregue como diccionarios."""
    from psycopg.rows import tuple_row

    with con.cursor(row_factory=tuple_row) as cur:
        cur.execute(sql, args)
        return cur.fetchall()


def cargar_con(con, ruta: str = "config/course.yaml") -> dict:
    filas = dict(_filas(con, "SELECT clave, valor FROM portal.config"))
    if "curso" not in filas:
        cfg = desde_yaml(ruta)
        guardar(con, "curso", {k: v for k, v in cfg.items() if k != "_rubricas"}, "siembra")
        for k, r in cfg["_rubricas"].items():
            guardar(con, f"rubrica:{k}", r, "siembra")
        return cfg
    cfg = filas["curso"]
    cfg["_rubricas"] = {k[len("rubrica:"):]: v for k, v in filas.items() if k.startswith("rubrica:")}
    return cfg


def guardar(con, clave: str, valor: dict, por: str) -> None:
    datos = json.dumps(valor, ensure_ascii=False)
    with con.cursor() as cur:
        cur.execute("""INSERT INTO portal.config (clave, valor, por) VALUES (%s, %s::jsonb, %s)
                       ON CONFLICT (clave) DO UPDATE SET valor = EXCLUDED.valor, actualizado = now(), por = EXCLUDED.por""",
                    (clave, datos, por))
        cur.execute("INSERT INTO portal.config_historial (clave, valor, por) VALUES (%s, %s::jsonb, %s)", (clave, datos, por))
    con.commit()


def periodos_anteriores(con) -> list[str]:
    return [f[0][len("periodo:"):] for f in _filas(con, "SELECT clave FROM portal.config WHERE starts_with(clave, 'periodo:') ORDER BY clave DESC")]


def cargar_periodo(con, periodo: str) -> dict | None:
    """Configuración y rúbricas con que cerró un período anterior."""
    filas = _filas(con, "SELECT valor FROM portal.config WHERE clave = %s", f"periodo:{periodo}")
    return {**filas[0][0]["curso"], "_rubricas": filas[0][0]["rubricas"]} if filas else None


def validar_periodo_nuevo(actual: dict, nuevo: dict, anteriores: list[str]) -> list[str]:
    """Errores que mezclarían los datos de dos períodos o dejarían mal las fechas."""
    errores = validar_curso(nuevo)
    if errores:
        return errores
    if not re.fullmatch(r"[A-Za-z0-9-]{2,12}", str(nuevo["periodo"])):
        errores.append("El período debe tener de 2 a 12 letras, números o guiones.")
    if str(nuevo["periodo"]) == str(actual["periodo"]) or str(nuevo["periodo"]) in anteriores:
        errores.append(f"El período {nuevo['periodo']} ya existe.")
    a, b = actual["repo_prefijo"], nuevo["repo_prefijo"]
    if not re.fullmatch(r"[A-Za-z0-9._-]{3,60}", b):
        errores.append("El prefijo solo admite letras, números, punto, guion y guion bajo.")
    if a.startswith(b) or b.startswith(a):
        errores.append("El prefijo debe ser distinto al del período actual: con él se separan los repos de cada período.")
    fechas = [str(nuevo["entregas"][k]["fecha"]) for k in sorted(nuevo["entregas"])]
    if fechas != sorted(set(fechas)):
        errores.append("Las fechas de las entregas deben ir en orden y no repetirse.")
    return errores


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
    from .entrevista import validar_reglas

    return errores + validar_reglas(cfg.get("simulador"))


def sin_rubricas(cfg: dict) -> dict:
    return {k: copy.deepcopy(v) for k, v in cfg.items() if k != "_rubricas"}
