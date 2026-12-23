"""El caso del simulador: qué sabe cada cliente y qué debe descubrir cada equipo.

Aquí solo está el formato. El contenido (hechos, reglas y soluciones) vive en la base de datos y se carga
desde el portal: este repositorio es público.

Dos niveles de revisión:
- `leer` rechaza lo que no se puede interpretar (campos desconocidos, referencias a algo que no existe).
- `validar` dice qué le falta a un borrador para poder publicarlo.
"""
from __future__ import annotations

import re

import yaml

TIPOS = {"funcional": "Funcional", "regla": "Regla de negocio", "excepcion": "Excepción", "permiso": "Permiso", "no_funcional": "No funcional"}
# Características de calidad de ISO/IEC 25010.
CALIDADES = {"adecuacion_funcional": "Adecuación funcional", "desempeno": "Eficiencia de desempeño", "compatibilidad": "Compatibilidad",
             "usabilidad": "Usabilidad", "fiabilidad": "Fiabilidad", "seguridad": "Seguridad", "mantenibilidad": "Mantenibilidad",
             "portabilidad": "Portabilidad"}
DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado")
IMPORTANCIAS = ("esencial", "deseable")
MIN_CALIDADES = 4
PRACTICA = " · práctica"  # los grupos de práctica del profesor viven en «período · práctica» y usan el caso de ese período

CAMPOS = {
    "caso": {"nombre", "presentacion", "clientes", "product_owner", "sistemas", "hechos"},
    "cliente": {"id", "nombre", "cargo", "saludo", "personalidad", "limites", "duracion", "horario"},
    "product_owner": {"nombre", "cargo", "personalidad", "limites"},
    "franja": {"dia", "desde", "hasta"},
    "sistema": {"id", "nombre", "descripcion", "prioridades", "por_cliente", "modulos"},
    "por_cliente": {"apertura", "situacion"},
    "modulo": {"id", "nombre", "tipo", "vistas"},
    "hecho": {"id", "sistema", "modulo", "clientes", "tipo", "calidad", "se_revela_si", "respuesta_vaga", "lo_que_dice", "referencia",
              "importancia", "contradice"},
}
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,39}")


class _Lector:
    """Recorre el documento anotando los errores con su ubicación, en vez de detenerse en el primero."""

    def __init__(self):
        self.errores: list[str] = []

    def error(self, donde: str, texto: str) -> None:
        self.errores.append(f"{donde}: {texto}")

    def mapa(self, dato, clase: str, donde: str) -> dict:
        if not isinstance(dato, dict):
            if dato not in (None, ""):
                self.error(donde, "se esperaba un grupo de campos")
            return {}
        if clase:
            for k in dato:
                if k not in CAMPOS[clase]:
                    self.error(donde, f"campo desconocido «{k}»")
        return dato

    def lista(self, dato, donde: str) -> list:
        if dato in (None, ""):
            return []
        if not isinstance(dato, list):
            self.error(donde, "se esperaba una lista")
            return []
        return dato

    def texto(self, m: dict, campo: str, donde: str, obligatorio: bool = False, maximo: int = 4000) -> str:
        v = m.get(campo)
        if v is not None and not isinstance(v, (str, int, float)):
            self.error(donde, f"«{campo}» debe ser un texto")
            return ""
        v = str(v if v is not None else "").strip()
        if obligatorio and not v:
            self.error(donde, f"falta «{campo}»")
        if len(v) > maximo:
            self.error(donde, f"«{campo}» supera {maximo} caracteres")
        return v

    def id(self, m: dict, donde: str, vistos: set) -> str:
        v = self.texto(m, "id", donde, True)
        if v and not ID.fullmatch(v):
            self.error(donde, f"identificador inválido «{v}» (letras, números, guion; sin espacios)")
        if v in vistos:
            self.error(donde, f"el identificador «{v}» está repetido")
        vistos.add(v)
        return v

    def opcion(self, valor: str, opciones, campo: str, donde: str) -> str:
        if valor not in opciones:
            self.error(donde, f"«{campo}» debe ser {', '.join(opciones)}; dice «{valor}»")
        return valor


def _minutos(hora: str) -> int | None:
    m = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", hora)
    return int(m[1]) * 60 + int(m[2]) if m else None


def _persona(lec: _Lector, m: dict, donde: str) -> dict:
    return {"nombre": lec.texto(m, "nombre", donde, True, 120), "cargo": lec.texto(m, "cargo", donde, False, 160),
            "personalidad": lec.texto(m, "personalidad", donde), "limites": lec.texto(m, "limites", donde)}


def _horario(lec: _Lector, dato, donde: str) -> list[dict]:
    franjas = []
    for n, f in enumerate(lec.lista(dato, donde), 1):
        d = f"{donde}, franja {n}"
        f = lec.mapa(f, "franja", d)
        dia = lec.texto(f, "dia", d, True).lower().replace("miercoles", "miércoles").replace("sabado", "sábado")
        lec.opcion(dia, DIAS, "dia", d)
        desde, hasta = lec.texto(f, "desde", d, True), lec.texto(f, "hasta", d, True)
        a, b = _minutos(desde), _minutos(hasta)
        if a is None or b is None or a >= b:
            lec.error(d, "las horas van como 08:00 y «hasta» debe ser posterior a «desde»")
            continue
        if any(x["dia"] == dia and _minutos(x["desde"]) < b and a < _minutos(x["hasta"]) for x in franjas):
            lec.error(d, "se cruza con otra franja del mismo día")
        franjas.append({"dia": dia, "desde": f"{a // 60:02d}:{a % 60:02d}", "hasta": f"{b // 60:02d}:{b % 60:02d}"})
    return franjas


def normalizar(dato) -> tuple[dict, list[str]]:
    """Caso con todos sus campos y tipos definidos, y los errores que impiden interpretarlo."""
    lec = _Lector()
    if not isinstance(dato, dict):
        return {}, ["El archivo no tiene la forma de un caso: descargue el ejemplo y úselo como guía."]
    dato = lec.mapa(dato, "caso", "caso")
    caso = {"nombre": lec.texto(dato, "nombre", "caso", True, 160), "presentacion": lec.texto(dato, "presentacion", "caso", False, 20000),
            "clientes": [], "product_owner": None, "sistemas": [], "hechos": []}
    ids_cliente: set = set()
    for n, c in enumerate(lec.lista(dato.get("clientes"), "clientes"), 1):
        donde = f"cliente {n}"
        c = lec.mapa(c, "cliente", donde)
        cid = lec.id(c, donde, ids_cliente)
        donde = f"cliente {cid or n}"
        dur = lec.texto(c, "duracion", donde) or "60"
        if not dur.isdecimal() or not 10 <= int(dur) <= 180:
            lec.error(donde, "«duracion» debe estar entre 10 y 180 minutos")
            dur = "60"
        caso["clientes"].append({"id": cid, **_persona(lec, c, donde), "saludo": lec.texto(c, "saludo", donde, False, 400), "duracion": int(dur), "horario": _horario(lec, c.get("horario"), donde)})
    if dato.get("product_owner"):
        caso["product_owner"] = _persona(lec, lec.mapa(dato["product_owner"], "product_owner", "product_owner"), "product_owner")

    def cliente(cid: str, donde: str) -> str:
        if cid not in ids_cliente:
            lec.error(donde, f"el cliente «{cid}» no existe")
        return cid

    modulos: dict[str, set] = {}
    ids_sistema: set = set()
    for n, s in enumerate(lec.lista(dato.get("sistemas"), "sistemas"), 1):
        donde = f"sistema {n}"
        s = lec.mapa(s, "sistema", donde)
        sid = lec.id(s, donde, ids_sistema)
        donde = f"sistema {sid or n}"
        por_cliente = {}
        for cid, x in lec.mapa(s.get("por_cliente"), "", donde).items():
            d = f"{donde}, cliente {cid}"
            x = lec.mapa(x, "por_cliente", d)
            por_cliente[cliente(str(cid), donde)] = {"apertura": lec.texto(x, "apertura", d), "situacion": lec.texto(x, "situacion", d)}
        nuevo = {"id": sid, "nombre": lec.texto(s, "nombre", donde, True, 120), "descripcion": lec.texto(s, "descripcion", donde),
                 "prioridades": lec.texto(s, "prioridades", donde), "por_cliente": por_cliente, "modulos": []}
        modulos[sid] = set()
        for k, m in enumerate(lec.lista(s.get("modulos"), donde), 1):
            d = f"{donde}, módulo {k}"
            m = lec.mapa(m, "modulo", d)
            mid = lec.id(m, d, modulos[sid])
            vistas = lec.mapa(m.get("vistas"), "", d)
            nuevo["modulos"].append({"id": mid, "nombre": lec.texto(m, "nombre", d, True, 120),
                                     "tipo": lec.opcion(lec.texto(m, "tipo", d) or "electivo", ("fijo", "electivo"), "tipo", d),
                                     "vistas": {cliente(str(c), d): lec.texto(vistas, c, d, False, 300) for c in vistas}})
        caso["sistemas"].append(nuevo)

    ids_hecho: set = set()
    for n, h in enumerate(lec.lista(dato.get("hechos"), "hechos"), 1):
        donde = f"hecho {n}"
        h = lec.mapa(h, "hecho", donde)
        hid = lec.id(h, donde, ids_hecho)
        donde = f"hecho {hid or n}"
        sid, mid = lec.texto(h, "sistema", donde, True), lec.texto(h, "modulo", donde)
        tipo = lec.opcion(lec.texto(h, "tipo", donde, True), TIPOS, "tipo", donde)
        calidad = lec.texto(h, "calidad", donde)
        if sid and sid not in modulos:
            lec.error(donde, f"el sistema «{sid}» no existe")
        elif mid and mid not in modulos.get(sid, set()):
            lec.error(donde, f"el sistema {sid} no tiene el módulo «{mid}»")
        elif not mid and tipo != "no_funcional":
            lec.error(donde, "falta «modulo» (solo un no funcional puede ser de todo el sistema)")
        if tipo == "no_funcional":
            lec.opcion(calidad, CALIDADES, "calidad", donde)
        elif calidad:
            lec.error(donde, "«calidad» solo aplica a los no funcionales")
        quienes = h.get("clientes")
        quienes = [quienes] if isinstance(quienes, str) and quienes else quienes
        conocen = list(dict.fromkeys(cliente(str(c), donde) for c in lec.lista(quienes, donde)))
        if not conocen:
            lec.error(donde, "falta indicar qué clientes lo conocen")
        caso["hechos"].append({"id": hid, "sistema": sid, "modulo": mid, "clientes": conocen, "tipo": tipo, "calidad": calidad,
                               **{k: lec.texto(h, k, donde) for k in ("se_revela_si", "respuesta_vaga", "lo_que_dice", "referencia")},
                               "importancia": lec.opcion(lec.texto(h, "importancia", donde) or "esencial", IMPORTANCIAS, "importancia", donde),
                               "contradice": lec.texto(h, "contradice", donde)})
    por_id = {h["id"]: h for h in caso["hechos"]}
    for h in caso["hechos"]:
        otro = por_id.get(h["contradice"])
        if h["contradice"] and (otro is None or otro["sistema"] != h["sistema"]):
            lec.error(f"hecho {h['id']}", f"contradice a «{h['contradice']}», que no existe en el mismo sistema")
        elif otro and set(otro["clientes"]) & set(h["clientes"]):
            lec.error(f"hecho {h['id']}", f"un mismo cliente conoce este hecho y el que lo contradice ({otro['id']})")
    return caso, lec.errores


def leer(texto: str) -> tuple[dict, list[str]]:
    """Caso desde YAML. Todo se lee como texto: así «14:00» no se convierte en número ni «no» en falso."""
    try:
        for evento in yaml.parse(texto, Loader=yaml.SafeLoader):
            if isinstance(evento, yaml.AliasEvent):
                return {}, ["El archivo usa referencias YAML (*nombre), que no se admiten."]
        dato = yaml.load(texto, Loader=yaml.BaseLoader)
    except (yaml.YAMLError, RecursionError) as e:
        marca = getattr(e, "problem_mark", None)
        return {}, ["El archivo no es YAML válido" + (f": revise la línea {marca.line + 1}." if marca else ".")]
    return normalizar(dato)


def escribir(caso: dict) -> str:
    return yaml.safe_dump(caso, allow_unicode=True, sort_keys=False, width=110)


def citas_por_semana(cliente: dict) -> int:
    return sum((_minutos(f["hasta"]) - _minutos(f["desde"])) // cliente["duracion"] for f in cliente["horario"])


def hechos_de(caso: dict, sistema: str) -> list[dict]:
    return [h for h in caso["hechos"] if h["sistema"] == sistema]


def nombre_sistema(caso: dict | None, sid: str) -> str:
    return next((s["nombre"] for s in (caso or {}).get("sistemas", []) if s["id"] == sid), sid)


def validar(caso: dict, equipos: int = 0) -> list[dict]:
    """Lo que falta para publicar: {donde: sistema o "", texto, hechos: [ids]}. Vacío = listo."""
    faltas: list[dict] = []

    def falta(texto: str, donde: str = "", hechos: list | None = None) -> None:
        faltas.append({"donde": donde, "texto": texto, "hechos": hechos or []})

    if not caso["clientes"]:
        falta("El caso no tiene clientes.")
    if not caso["sistemas"]:
        falta("El caso no tiene sistemas.")
    necesarios = max(equipos, len(caso["sistemas"]))
    for c in caso["clientes"]:
        if not c["personalidad"]:
            falta(f"{c['nombre']} no tiene personalidad descrita.")
        if citas_por_semana(c) < necesarios:
            falta(f"{c['nombre']} puede atender {citas_por_semana(c)} citas de {c['duracion']} minutos por semana y se necesitan {necesarios}.")
    for s in caso["sistemas"]:
        sid, hechos = s["id"], hechos_de(caso, s["id"])
        for campo, texto in (("se_revela_si", "no dicen qué pregunta los descubre"), ("lo_que_dice", "no tienen las palabras del cliente"),
                             ("referencia", "no tienen el requisito de referencia")):
            vacios = [h["id"] for h in hechos if not h[campo]]
            if vacios:
                falta(f"{len(vacios)} hechos {texto}.", sid, vacios)
        directos = [h["id"] for h in hechos if h["importancia"] == "esencial" and not h["respuesta_vaga"]]
        if directos:
            falta(f"{len(directos)} hechos esenciales no tienen una primera respuesta vaga: el equipo no tendría que repreguntar.", sid, directos)
        fijos = [m for m in s["modulos"] if m["tipo"] == "fijo"]
        if not fijos:
            falta("No tiene módulos fijos.", sid)
        for m in fijos:
            suyos = [h for h in hechos if h["modulo"] == m["id"]]
            if not any(h["importancia"] == "esencial" for h in suyos):
                falta(f"El módulo fijo {m['id']} {m['nombre']} no tiene hechos esenciales.", sid)
            if len({c for h in suyos for c in h["clientes"]}) < 2:
                falta(f"El módulo fijo {m['id']} {m['nombre']} lo conoce menos de dos clientes: no se podría contrastar.", sid)
        electivos = {m["id"] for m in s["modulos"] if m["tipo"] == "electivo"}
        mal = [h["id"] for h in hechos if h["importancia"] == "esencial" and h["modulo"] in electivos]
        if mal:
            falta(f"{len(mal)} hechos esenciales están en módulos que el equipo puede no elegir.", sid, mal)
        calidades = {h["calidad"] for h in hechos if h["tipo"] == "no_funcional"}
        if len(calidades) < MIN_CALIDADES:
            falta(f"Tiene requisitos no funcionales de {len(calidades)} características de calidad; deben ser al menos {MIN_CALIDADES}.", sid)
        sin_medida = [h["id"] for h in hechos if h["tipo"] == "no_funcional" and h["referencia"] and not re.search(r"\d", h["referencia"])]
        if sin_medida:
            falta(f"{len(sin_medida)} requisitos no funcionales no tienen una medida en su referencia.", sid, sin_medida)
        if not any(h["contradice"] for h in hechos):
            falta("No hay ninguna contradicción entre clientes.", sid)
        mudos = [c["nombre"] for c in caso["clientes"] if not any(c["id"] in h["clientes"] for h in hechos)]
        if mudos:
            falta(f"No tienen nada que contar: {', '.join(mudos)}.", sid)
    return faltas
