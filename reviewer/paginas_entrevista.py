"""Entrevistas con los clientes simulados: agenda y sala del equipo, y seguimiento del profesor.

- Un estudiante solo ve las citas de su equipo. El equipo sale de su cuenta, nunca de la dirección.
- Lo que se desbloqueó en cada pregunta solo se muestra al personal del curso.
- La conversación va en un marco que se recarga solo, así todo el equipo la sigue sin JavaScript y sin perder lo
  que está escribiendo.
"""
from __future__ import annotations

import datetime as dt
import json
import time
from urllib.parse import urlencode

from flask import Response, abort, g, redirect, request

from . import comprension as co, configuracion, entrevista as en, paginas_caso, portal as p
from .caso import CALIDADES, DIAS, PRACTICA, TIPOS, hechos_de, nombre_sistema
from .github import GitHubError
from .sitio import CSS, E, _hero, _kpis, _tabla

# Horas locales sin zona: la base convierte con la zona de la sesión y también da la hora actual.
CITAS = """SELECT c.id, c.equipo_id, c.periodo, c.sistema, c.cliente, c.modulo, c.objetivo, c.preguntas, c.creada_por, c.devuelta, c.abierta,
  c.inicio::timestamp AS inicio, c.fin::timestamp AS fin, c.cierre::timestamp AS cierre, c.cancelada, c.cerrada, c.cerrada::timestamp AS cerrada_local, localtimestamp AS ahora,
  e.clase, e.codigo, e.nombre AS equipo, coalesce(m.respondidas, 0) AS respondidas, coalesce(m.fallidas, 0) AS fallidas,
  a.actas, a.acta_entregada, a.acta_tarde
  FROM sim.citas c JOIN sim.equipos e ON e.id = c.equipo_id LEFT JOIN (
    SELECT cita_id, count(*) FILTER (WHERE estado = 'listo') AS respondidas, count(*) FILTER (WHERE estado = 'fallido') AS fallidas
    FROM sim.mensajes WHERE de = 'equipo' GROUP BY cita_id) m ON m.cita_id = c.id
  CROSS JOIN LATERAL (SELECT count(*) AS actas, coalesce(bool_or(entregada IS NOT NULL), false) AS acta_entregada,
    coalesce(bool_and(tarde) FILTER (WHERE entregada IS NOT NULL), false) AS acta_tarde FROM sim.actas WHERE cita_id = c.id) a """
MARGEN_FALLA = dt.timedelta(minutes=15)  # lo máximo que se corre el cierre por fallas del servicio
AVISO_DATOS = ("La conversación queda guardada: la ven su equipo, el profesor y los monitores. El cliente es un personaje simulado con un servicio "
               "externo de inteligencia artificial; no escriban datos personales reales.")
ROTULOS = {"semanas": "Semanas del proyecto", "semanas_contexto": "Semanas de contexto", "citas_por_semana": "Citas por equipo a la semana",
           "horas_cancelar": "Horas mínimas para cancelar", "preguntas_minimas": "Preguntas preparadas", "dias_agenda": "Días de anticipación",
           "horas_acta": "Horas para entregar el acta"}
NIVELES = {None: ("neu", "no preguntado"), "mencionado": ("warn", "mencionado sin aclarar"), "obtenido": ("ok", "obtenido")}


def citas(donde: str, *args) -> list[dict]:
    return p.q(CITAS + donde + " ORDER BY c.inicio", *args)


def _fecha(x: dt.datetime) -> str:
    return f"{(*DIAS, 'domingo')[x.weekday()]} {x:%d/%m} · {x:%H:%M}"


def _chip(c: dict) -> str:
    clase, texto = en.ESTADOS[en.estado(c)]
    return f'<span class="chip {clase}">{texto}</span>' + (' <span class="chip neu">devuelta</span>' if c["devuelta"] else "")


def chip_acta(c: dict, regla: dict) -> str:
    """Cómo va el acta de una cita. Vacío si la entrevista no se hizo."""
    if en.estado(c) != "realizada":
        return ""
    vence = co.limite(c, regla)
    clase, texto = (("warn", "entregada tarde") if c["acta_tarde"] else ("ok", "entregada")) if c["acta_entregada"] else \
        ("bad", "vencida") if c["ahora"] > vence else ("warn", f"{'borrador' if c['actas'] else 'pendiente'} · vence {vence:%d/%m %H:%M}")
    return f'<span class="chip {clase}">{texto}</span>'


def _nombre_modulo(caso: dict | None, sistema: str, modulo: str) -> str:
    s = next((x for x in (caso or {}).get("sistemas", []) if x["id"] == sistema), {"modulos": []})
    return next((m["nombre"] for m in s["modulos"] if m["id"] == modulo), modulo or "Contexto general")


def chip_nivel(nivel: str | None) -> str:
    return f'<span class="chip {co.NIVELES[nivel][0]}">{co.NIVELES[nivel][1]}</span>' if nivel else "—"


def lista_hechos(hechos: list[dict]) -> str:
    """Sugerencias para los campos de `formulario_hechos`. Va una vez por página."""
    return '<datalist id="hechos">' + "".join(f'<option value="{E(h["id"])}">{E(h["referencia"][:120])}</option>' for h in hechos) + "</datalist>"


def formulario_hechos(accion: str, actuales: list[dict], extra: str = "") -> str:
    """Corrección del profesor: hasta tres hechos con su nivel."""
    filas = ""
    for n in range(co.MAX_HECHOS):
        h = actuales[n] if n < len(actuales) else {"id": "", "nivel": "completo"}
        opciones = "".join(f'<option value="{k}"{" selected" if k == h["nivel"] else ""}>{t}</option>' for k, (_, t) in co.NIVELES.items())
        filas += (f'<div style="display:flex;gap:6px;margin-bottom:6px"><input type="text" name="hecho" list="hechos" aria-label="Hecho {n + 1}" placeholder="Hecho" value="{E(h["id"])}">'
                  f'<select name="nivel" aria-label="Cómo quedó el hecho {n + 1}">{opciones}</select></div>')
    return f'<details><summary>Corregir</summary><form method="post" action="{accion}" class="f" style="min-width:300px">{p.campo_csrf()}<div>{filas}</div>{extra}<div><button class="btn peq">Guardar</button></div></form></details>'


def leer_hechos(validos: set) -> tuple[list[dict], str]:
    """Lo que envió `formulario_hechos` y el primer error."""
    pares = [(i.strip(), n) for i, n in zip(request.form.getlist("hecho"), request.form.getlist("nivel")) if i.strip()]
    mal = next((i for i, n in pares if i not in validos or n not in co.NIVELES), None)
    return [{"id": i, "nivel": n} for i, n in dict(pares[:co.MAX_HECHOS]).items()], f"El hecho «{mal}» no existe en este sistema." if mal else ""


def _nombre_cliente(caso: dict | None, cid: str) -> str:
    return next((x["nombre"] for x in (caso or {}).get("clientes", []) if x["id"] == cid), cid)


def practica(c: dict) -> bool:
    """Si la cita es de un grupo de práctica del profesor."""
    return c["periodo"].endswith(PRACTICA)


def como_grupo(c: dict) -> bool:
    """Si el profesor está actuando como el equipo. Con `?ver=profesor` vuelve a su vista."""
    return practica(c) and p.es_admin() and request.args.get("ver") != "profesor"


def niveles_de(filas: list[dict]) -> dict:
    """{hecho: nivel más alto} a partir de filas con hecho y nivel."""
    n = {}
    for f in filas:
        if n.get(f["hecho"]) != "obtenido":
            n[f["hecho"]] = f["nivel"]
    return n


def registrar(app, cfg, cfg_vista) -> None:
    def personal() -> bool:
        return g.usuario["rol"] in p.PERSONAL

    def mi_grupo() -> dict | None:
        filas = p.q("""SELECT e.* FROM sim.integrantes i JOIN sim.equipos e ON e.id = i.equipo_id
                       WHERE i.login = %s AND i.periodo = %s AND e.activo""", g.usuario["login"], str(cfg()["periodo"]))
        return filas[0] if filas else None

    def cita_o_404(cid: int, del_equipo: bool = False) -> dict:
        """La cita, si quien la pide puede verla. `del_equipo`: además debe ser integrante del equipo."""
        filas = citas("WHERE c.id = %s", cid) or abort(404)
        if practica(filas[0]) and p.es_admin():
            return filas[0]
        if del_equipo or not personal():
            e = mi_grupo()
            if e is None or e["id"] != filas[0]["equipo_id"]:
                p.denegar(404)
        return filas[0]

    def contexto(e: dict | None) -> tuple[dict | None, dict | None]:
        caso = paginas_caso.publicado(e["periodo"]) if e else None
        return caso, next((s for s in (caso or {}).get("sistemas", []) if s["id"] == e["sistema"]), None) if e else None

    # ------------------------------------------------------------ agenda del equipo
    @app.get("/entrevistas", endpoint="citas")
    def agenda():
        if personal():
            return redirect("simulador")
        e, r, c = mi_grupo(), p.raiz(), cfg()
        caso, sistema = contexto(e)
        if not sistema:
            return p.responder("Entrevistas", _hero("Clientes simulados", "Entrevistas")
                               + '<div class="aviso">Las entrevistas se abren cuando el profesor publique el caso y le asigne un sistema a su equipo.</div>', "entrevistas")
        regla, lista = en.reglas(c), citas("WHERE c.equipo_id = %s", e["id"])
        hoy = p.q("SELECT localtimestamp::date AS d")[0]["d"]
        n = en.semana(regla, hoy)
        esta = sum(en.cuenta_en_tope(x) and en.lunes(x["inicio"].date()) == en.lunes(hoy) for x in lista)
        filas = [[_fecha(x["inicio"]), E(_nombre_cliente(caso, x["cliente"])), E(_nombre_modulo(caso, x["sistema"], x["modulo"])), E(x["objetivo"]), _chip(x),
                  f'<a href="{r}entrevistas/{x["id"]}/acta">{chip_acta(x, regla)}</a>' if chip_acta(x, regla) else "—",
                  f'<a href="{r}entrevistas/{x["id"]}">{"Entrar" if en.estado(x) == "en_curso" else "Abrir"}</a>'] for x in reversed(lista)]
        personas = "".join(f'<div class="card"><h3>{E(x["nombre"])}</h3><p class="mut">{E(x["cargo"])}</p><a class="btn peq" href="{r}entrevistas/reservar/{E(x["id"])}">Ver horas y reservar</a></div>'
                           for x in caso["clientes"])
        momento = f"Semana {n} de {regla['semanas']} · {en.etapa(regla, n)}" if n and 1 <= n <= regla["semanas"] else "Clientes simulados"
        cuerpo = (_hero(E(momento), "Entrevistas", f"Citas de esta semana: {esta} de {regla['citas_por_semana']}. Ustedes deciden a quién entrevistan, cuándo y sobre qué módulo.")
                  + f"<h2>Con quién pueden hablar</h2><div class=grid>{personas}</div><h2>Sus citas</h2>"
                  + (_tabla(["Cuándo", "Cliente", "Tema", "Objetivo", "Estado", "Acta", ""], filas) if filas else '<p class="mut">Todavía no han reservado ninguna.</p>')
                  + f'<p class="mut" style="margin-top:14px">{E(AVISO_DATOS)}</p>')
        return p.responder("Entrevistas", cuerpo, "entrevistas")

    @app.route("/entrevistas/reservar/<ident>", methods=["GET", "POST"])
    def cita_reservar(ident):
        e, r, c = mi_grupo() or abort(404), p.raiz(), cfg()
        caso, sistema = contexto(e)
        cliente = next((x for x in (caso or {}).get("clientes", []) if x["id"] == ident), None)
        if not sistema or not cliente:
            abort(404)
        regla, f = en.reglas(c), request.form
        ahora = p.q("SELECT localtimestamp AS t")[0]["t"]
        libres = [x for x in en.franjas(cliente, ahora, regla["dias_agenda"]) if en.en_semestre(regla, x.date())]
        dur = dt.timedelta(minutes=cliente["duracion"])
        try:
            elegida = dt.datetime.fromisoformat(request.values.get("hora", ""))
        except ValueError:
            elegida = None
        elegida = elegida if elegida in libres else None
        objetivo, texto, modulo = (f.get(x, "").strip() for x in ("objetivo", "preguntas", "modulo"))
        preguntas = [x.strip() for x in texto.splitlines() if x.strip()]
        errores = []
        if request.method == "POST":
            if elegida is None:
                errores.append("Esa hora ya no está disponible: elija otra.")
            if not 10 <= len(objetivo) <= 500:
                errores.append("Escriba el objetivo de la entrevista (entre 10 y 500 caracteres).")
            if len({x.lower() for x in preguntas}) < regla["preguntas_minimas"]:
                errores.append(f"Prepare al menos {regla['preguntas_minimas']} preguntas distintas, una por línea.")
            if len(texto) > 6000:
                errores.append("Las preguntas superan 6000 caracteres.")
            if modulo and modulo not in {m["id"] for m in sistema["modulos"]}:
                errores.append("Elija un tema de la lista.")
            if f.get("enterados") != "1":
                errores.append("Confirme que el equipo sabe que la conversación queda guardada.")
            if not errores:
                nueva, motivo = reservar(e, cliente["id"], modulo, elegida, elegida + dur, objetivo, preguntas, regla)
                if nueva:
                    p.auditar("cita_reservada", f"cita {nueva}: {e['clase']} {e['codigo']} con {cliente['nombre']}, {elegida:%Y-%m-%d %H:%M}")
                    p.avisar("Cita reservada.")
                    return redirect(f"../{nueva}")
                errores.append(motivo)
        ocupadas = p.q("""SELECT inicio::timestamp AS a, fin::timestamp AS b, cliente = %s AS del_cliente FROM sim.citas
                          WHERE cancelada IS NULL AND fin > now() AND ((periodo = %s AND cliente = %s) OR equipo_id = %s)""", ident, e["periodo"], ident, e["id"])
        dias: dict = {}
        for x in libres:
            dias.setdefault(x.date(), []).append(x)
        tarjetas = []
        for dia, horas in dias.items():
            botones = []
            for x in horas:
                choque = [o for o in ocupadas if o["a"] < x + dur and x < o["b"]]
                if choque:
                    botones.append(f'<span class="chip neu" title="{"Otro equipo o una cita suya" if any(o["del_cliente"] for o in choque) else "Su equipo tiene otra cita"}"><s>{x:%H:%M}</s></span>')
                else:
                    botones.append(f'<a class="btn peq {"" if x == elegida else "sec"}" href="?hora={x:%Y-%m-%dT%H:%M}#datos">{x:%H:%M}</a>')
            n = en.semana(regla, dia)
            tarjetas.append(f'<div class="card"><h3>{E(DIAS[dia.weekday()])} {dia:%d/%m}{f" <span class=mut>· semana {n}</span>" if n else ""}</h3><div style="display:flex;flex-wrap:wrap;gap:6px">{"".join(botones)}</div></div>')
        temas = "".join(f'<option value="{E(m["id"])}"{" selected" if m["id"] == modulo else ""}>{E(m["nombre"])}</option>' for m in sistema["modulos"])
        campo_hora = f'<input type="hidden" name="hora" value="{elegida:%Y-%m-%dT%H:%M}">' if elegida else ""
        if errores:  # lo escrito se conserva y la hora se puede cambiar aquí mismo
            abiertas = [x for x in libres if not any(o["a"] < x + dur and x < o["b"] for o in ocupadas)]
            campo_hora = '<div><label for="ho">Hora</label><select id="ho" name="hora">' + "".join(
                f'<option value="{x:%Y-%m-%dT%H:%M}"{" selected" if x == elegida else ""}>{_fecha(x)}</option>' for x in abiertas) + "</select></div>"
        formulario = f"""<h2 id="datos">{_fecha(elegida) if elegida else "Su reserva"}</h2><div class="card"><form method="post" action="?" class="f">{p.campo_csrf()}{campo_hora}
<div><label for="mo">Tema principal</label><select id="mo" name="modulo"><option value="">Contexto general</option>{temas}</select></div>
<div><label for="ob">Objetivo: qué necesitan entender al terminar</label><input id="ob" type="text" name="objetivo" maxlength="500" required value="{E(objetivo)}"></div>
<div><label for="pr">Preguntas preparadas, una por línea (mínimo {regla["preguntas_minimas"]})</label><textarea id="pr" name="preguntas" required style="min-height:160px;font-family:inherit">{E(texto)}</textarea>
<div class="mut" style="font-size:13px">Son el punto de partida. En la entrevista pueden preguntar y repreguntar todo lo que alcancen.</div></div>
<label style="font-weight:400"><input type="checkbox" name="enterados" value="1" required> El equipo está enterado. {E(AVISO_DATOS)}</label>
<div><button class="btn">Reservar</button> <span class="mut" style="font-size:13px">Se puede cancelar hasta {regla["horas_cancelar"]} horas antes.</span></div></form></div>""" if elegida or errores else ""
        cuerpo = (_hero(f'<a href="{r}entrevistas">Entrevistas</a> · reservar', E(cliente["nombre"]), f'{E(cliente["cargo"])} · citas de {cliente["duracion"]} minutos')
                  + paginas_caso._fallas("No se reservó.", errores) + formulario + "<h2>Elija una hora</h2>"
                  + (f'<div class="grid">{"".join(tarjetas)}</div>' if tarjetas else '<div class="aviso">No hay horas disponibles por ahora.</div>'))
        return p.responder("Reservar", cuerpo, "entrevistas", 400 if errores else 200)

    def reservar(e, cliente, modulo, inicio, fin, objetivo, preguntas, regla) -> tuple[int | None, str]:
        """Guarda la cita si la hora sigue libre y el equipo tiene cupo esa semana. Una reserva a la vez."""
        with p._con().transaction():
            p.q("SELECT pg_advisory_xact_lock(424247)")
            choques = p.q("""SELECT equipo_id FROM sim.citas WHERE cancelada IS NULL AND inicio < %s AND fin > %s
                             AND ((periodo = %s AND cliente = %s) OR equipo_id = %s)""", fin, inicio, e["periodo"], cliente, e["id"])
            if choques:
                return None, ("Su equipo ya tiene una cita a esa hora." if any(x["equipo_id"] == e["id"] for x in choques) else "Otro equipo acaba de tomar esa hora: elija otra.")
            suyas = [x for x in citas("WHERE c.equipo_id = %s", e["id"]) if en.lunes(x["inicio"].date()) == en.lunes(inicio.date())]
            if sum(map(en.cuenta_en_tope, suyas)) >= regla["citas_por_semana"]:
                return None, f"Esa semana ya tienen {regla['citas_por_semana']} citas, que es el máximo. Pueden reservar para otra semana."
            fila = p.q("""INSERT INTO sim.citas (equipo_id, periodo, sistema, cliente, modulo, inicio, fin, cierre, objetivo, preguntas, creada_por)
                          VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s) RETURNING id""",
                       e["id"], e["periodo"], e["sistema"], cliente, modulo, inicio, fin, fin, objetivo, json.dumps(preguntas, ensure_ascii=False), g.usuario["login"])
        p._con().commit()
        return fila[0]["id"], ""

    # ------------------------------------------------------------ sala
    def conocidos(c: dict) -> bool:
        """Si el equipo ya habló con este cliente en otra cita."""
        return bool(p.q("SELECT 1 FROM sim.citas c JOIN sim.mensajes m ON m.cita_id = c.id WHERE c.equipo_id = %s AND c.cliente = %s AND c.id <> %s AND m.de = 'equipo' LIMIT 1",
                        c["equipo_id"], c["cliente"], c["id"]))

    def habla(c: dict) -> str:
        """Quién escribe. En un grupo de práctica lo elige el profesor."""
        if not practica(c):
            return g.usuario["login"]
        x = request.values.get("quien", "")
        return x if x in en.PRACTICANTES else next(iter(en.PRACTICANTES))

    def abrir_sala(c: dict, caso: dict) -> None:
        """Registra la asistencia y, la primera vez, deja el saludo del cliente."""
        p.ejecutar("INSERT INTO sim.asistencias (cita_id, login) VALUES (%s, %s) ON CONFLICT DO NOTHING", c["id"], habla(c))
        if c["abierta"]:
            return
        saludo = en.saludo(next(x for x in caso["clientes"] if x["id"] == c["cliente"]), c["ahora"], conocidos(c))
        p.ejecutar("""WITH a AS (UPDATE sim.citas SET abierta = now() WHERE id = %s AND abierta IS NULL RETURNING id)
                      INSERT INTO sim.mensajes (cita_id, de, texto) SELECT id, 'cliente', %s FROM a""", c["id"], saludo)

    def sala(c: dict, texto: str = "", error: str = ""):
        r, caso, est = p.raiz(), paginas_caso.publicado(c["periodo"]), en.estado(c)
        base, soy = f'{r}entrevistas/{c["id"]}', not personal() or como_grupo(c)
        disponible = caso and any(x["id"] == c["cliente"] for x in caso["clientes"]) and any(x["id"] == c["sistema"] for x in caso["sistemas"])
        if soy and est == "en_curso" and disponible:
            abrir_sala(c, caso)
        marco = f'<iframe title="Conversación" src="{base}/conversacion{"" if soy else "?ver=profesor"}" style="width:100%;height:58vh;border:1px solid var(--bd);border-radius:12px;background:var(--card)"></iframe>'
        volver = f'<a href="{r}entrevistas">Entrevistas</a>' if soy else f'<a href="{r}simulador">Entrevistas</a> · <a href="{r}simulador/{c["equipo_id"]}">{E(c["clase"])} {E(c["codigo"])}</a>'
        hero = _hero(volver, E(_nombre_cliente(caso, c["cliente"])), f'{_fecha(c["inicio"])} a {c["fin"]:%H:%M} · {E(_nombre_modulo(caso, c["sistema"], c["modulo"]))} · {_chip(c)}')
        if practica(c):
            volver = f'<a href="{r}pruebas/grupos/{c["equipo_id"]}">Práctica · grupo {E(c["codigo"])}</a>'
        elegir = "" if not practica(c) else '<div><label for="qu">Quién habla</label><select id="qu" name="quien">' + "".join(
            f'<option value="{E(n)}"{" selected" if n == habla(c) else ""}>{E(n)} · {E(rol)}</option>' for n, rol in en.PRACTICANTES.items()) + "</select></div>"
        preparacion = (f'<h3>Objetivo</h3><p>{E(c["objetivo"])}</p><h3>Preguntas preparadas</h3><ol style="margin:0;padding-left:20px">'
                       + "".join(f"<li>{E(x)}</li>" for x in c["preguntas"]) + "</ol>")
        partes = [hero, paginas_caso._fallas("No se envió.", [error] if error else [])]
        if practica(c) and p.es_admin():
            partes.append(f'<p class="mut">{"Usted actúa como el equipo: ve lo mismo que un estudiante." if soy else "Vista del profesor: junto a cada mensaje aparece qué hecho desbloqueó."} '
                          f'<a href="{base}{"?ver=profesor" if soy else ""}">{"Ver como profesor" if soy else "Volver a actuar como el equipo"}</a></p>')
        if est == "en_curso":
            if not disponible:
                partes.append('<div class="aviso">El cliente no está disponible en este momento. Avísenle al profesor.</div>')
            elif soy:
                partes.append(f"""<div class="card" style="margin-bottom:14px"><form method="post" action="{base}/preguntar" class="f">{p.campo_csrf()}
{elegir}<div><label for="te">Su mensaje</label><textarea id="te" name="texto" required autofocus maxlength="{en.MAX_PREGUNTA}" style="min-height:76px;font-family:inherit">{E(texto)}</textarea></div>
<div><button class="btn">Enviar</button> <span class="mut" style="font-size:13px">Salude y diga quién es y qué hace en el equipo: el cliente no lo sabe. La respuesta tarda unos segundos. Lo más reciente aparece arriba y lo ve todo el equipo.</span></div></form></div>""")
            partes.append(marco + f'<details style="margin-top:14px"><summary>Su preparación</summary><div class="card">{preparacion}</div></details>')
            if soy:
                partes.append(f"""<details style="margin-top:14px"><summary>Terminar antes de tiempo</summary><form method="post" action="{base}/terminar" class="card">{p.campo_csrf()}
<label><input type="checkbox" name="confirmar" value="1" required> La entrevista se cierra para todo el equipo y no se puede reabrir</label>
<p style="margin-top:10px"><button class="btn peligro peq">Terminar la entrevista</button></p></form></details>""")
        else:
            if est == "programada":
                partes.append(f'<div class="aviso" style="margin-bottom:14px">La sala abre el {_fecha(c["inicio"])}. Vuelva a cargar esta página a esa hora.</div>')
            regla = en.reglas(cfg())
            if est == "realizada":
                destino = f"{base}/acta" if soy else f'{r}simulador/citas/{c["id"]}/acta'
                partes.append(f'<div class="card" style="margin-bottom:14px"><h3>Acta {chip_acta(c, regla)}</h3><p>'
                              + (f"Escriban lo que entendieron. Plazo: {_fecha(co.limite(c, regla))}." if soy else "La escribe el equipo; aquí se compara con el caso.")
                              + f'</p><a class="btn peq" href="{destino}">{"Abrir el acta" if c["actas"] or not soy else "Escribir el acta"}</a></div>')
            partes.append(f'<div class="card">{preparacion}</div>')
            if c["abierta"]:
                asist = p.q("SELECT coalesce(u.nombre, a.login) AS n FROM sim.asistencias a LEFT JOIN portal.usuarios u USING (login) WHERE a.cita_id = %s ORDER BY a.hora", c["id"])
                partes.append(f'<h2>Conversación</h2><p class="mut">Entraron: {E(", ".join(x["n"] for x in asist))}</p>' + marco)
            limite = dt.timedelta(hours=en.reglas(cfg())["horas_cancelar"])
            if est == "programada" and (c["inicio"] - c["ahora"] >= limite if soy else p.es_admin()):
                partes.append(f'<form method="post" action="{base}/cancelar" style="margin-top:14px">{p.campo_csrf()}<button class="btn peligro peq">Cancelar la cita</button></form>')
            if p.es_admin() and not practica(c) and est in ("realizada", "no_asistio") and not c["devuelta"]:
                partes.append(f'<form method="post" action="{r}simulador/citas/{c["id"]}/devolver" style="margin-top:14px">{p.campo_csrf()}<button class="btn sec peq">Devolver el cupo</button> '
                              '<span class="mut">El equipo podrá reservar una cita más en esa misma semana.</span></form>')
        return p.responder("Entrevista", "".join(partes), "pruebas" if practica(c) else "entrevistas" if soy else "simulador", 400 if error else 200)

    @app.get("/entrevistas/<int:cid>")
    def cita(cid):
        return sala(cita_o_404(cid))

    @app.get("/entrevistas/<int:cid>/conversacion")
    def cita_conversacion(cid):
        c = cita_o_404(cid)
        viva, marcas = en.estado(c) == "en_curso", personal() and not como_grupo(c)
        caso = paginas_caso.publicado(c["periodo"])
        hechos: dict = {}
        if marcas:
            for x in p.q("SELECT mensaje_id, hecho, nivel FROM sim.hechos_obtenidos WHERE cita_id = %s ORDER BY hecho", cid):
                hechos.setdefault(x["mensaje_id"], []).append(x)
        filas = []
        for m in p.q("""SELECT m.*, m.hora::timestamp AS hora, coalesce(u.nombre, m.login) AS nombre FROM sim.mensajes m
                        LEFT JOIN portal.usuarios u ON u.login = m.login WHERE m.cita_id = %s ORDER BY m.id""", cid):
            quien = _nombre_cliente(caso, c["cliente"]) if m["de"] == "cliente" else m["nombre"]
            nota = {"pendiente": '<div class="mut">El cliente está respondiendo…</div>',
                    "fallido": '<div class="chip warn">El cliente no pudo responder. Hagan la pregunta otra vez; el tiempo perdido se repone.</div>'}.get(m["estado"], "")
            if marcas and m["de"] == "equipo" and m["estado"] == "listo":
                chips = "".join(f' <a target="_top" href="../../simulador/{c["equipo_id"]}"><span class="chip {NIVELES[h["nivel"]][0]}">{E(h["hecho"])} · {NIVELES[h["nivel"]][1]}</span></a>' for h in hechos.get(m["id"], []))
                nota = f'<div style="margin-top:4px"><span class="chip {"bad" if m["clase"] == "indebida" else "neu"}">{E(en.CLASES.get(m["clase"], "Otra"))}</span>{chips}</div>'
            filas.append(f'<div class="m {m["de"]}"><div class="mut">{E(quien)} · {m["hora"]:%H:%M}</div><div>{E(m["texto"]).replace(chr(10), "<br>")}</div>{nota}</div>')
        if viva:
            falta = max(int((c["cierre"] - c["ahora"]).total_seconds() // 60), 0)
            estado = f'<span class="chip {"warn" if falta < 5 else "ok"}">{"Queda menos de 1 minuto" if falta < 1 else f"Quedan {falta} min"}</span>'
            filas.reverse()  # en vivo, lo último arriba: el marco se recarga sin mover la lectura
        else:
            estado = '<span class="chip neu">Entrevista cerrada</span>' if en.estado(c) != "programada" else ""
        return Response(f"""<!doctype html><html lang="es"><head><meta charset="utf-8">{'<meta http-equiv="refresh" content="4">' if viva else ""}<title>Conversación</title><style>{CSS}
body{{background:var(--card);padding:12px}}.m{{padding:10px 12px;border-radius:10px;margin:10px 0;max-width:85%;background:var(--bg)}}
.m.equipo{{margin-left:auto;background:color-mix(in srgb,var(--acc) 10%,transparent)}}.m .mut{{font-size:12px}}</style></head>
<body><div>{estado}</div>{"".join(filas) or '<p class="mut">Sin mensajes.</p>'}</body></html>""")

    @app.post("/entrevistas/<int:cid>/preguntar")
    def cita_preguntar(cid):
        c, texto = cita_o_404(cid, del_equipo=True), request.form.get("texto", "").strip()
        if en.estado(c) != "en_curso":
            p.avisar("La entrevista no está abierta.", "bad")
            return redirect(f"../{cid}" + ("?" + urlencode({"quien": habla(c)}) if practica(c) else ""))
        if not texto or len(texto) > en.MAX_PREGUNTA:
            return sala(c, texto, f"Escriba una pregunta de hasta {en.MAX_PREGUNTA} caracteres.")
        if c["respondidas"] >= en.MAX_POR_CITA:
            return sala(c, texto, f"Llegaron al máximo de {en.MAX_POR_CITA} mensajes de esta entrevista.")
        caso = paginas_caso.publicado(c["periodo"])
        if not caso or not any(x["id"] == c["cliente"] for x in caso["clientes"]) or not any(x["id"] == c["sistema"] for x in caso["sistemas"]):
            return sala(c, texto, "El cliente no está disponible en este momento. Avísenle al profesor.")
        # Una pregunta a la vez. Si un proceso murió respondiendo, la marca caduca a los 3 minutos.
        if not p.ejecutar("""UPDATE sim.citas SET ocupada = now() WHERE id = %s AND cancelada IS NULL AND cerrada IS NULL AND now() < cierre
                             AND (ocupada IS NULL OR ocupada < now() - interval '3 minutes') RETURNING id""", cid):
            return sala(c, texto, "El cliente está respondiendo otra pregunta de su equipo. Espere unos segundos.")
        inicio = time.perf_counter()
        abrir_sala(c, caso)
        p.ejecutar("UPDATE sim.mensajes SET estado = 'fallido' WHERE cita_id = %s AND estado = 'pendiente'", cid)
        previos = p.q("SELECT de, login, texto FROM sim.mensajes WHERE cita_id = %s AND estado = 'listo' ORDER BY id", cid)
        mid = p.ejecutar("INSERT INTO sim.mensajes (cita_id, de, login, texto, estado) VALUES (%s, 'equipo', %s, %s, 'pendiente') RETURNING id", cid, habla(c), texto)[0]["id"]
        niveles = niveles_de(p.q("""SELECT h.hecho, h.nivel FROM sim.hechos_obtenidos h JOIN sim.citas c ON c.id = h.cita_id
                                    WHERE c.equipo_id = %s AND c.cliente = %s""", c["equipo_id"], c["cliente"]))
        integrantes = [{"login": n, "nombre": n, "github": None} for n in en.PRACTICANTES] if practica(c) else p.q("SELECT i.login, i.github, u.nombre FROM sim.integrantes i JOIN portal.usuarios u USING (login) WHERE i.equipo_id = %s", c["equipo_id"])
        yo, ya = habla(c), conocidos(c)
        p._con().commit()  # nada queda bloqueado mientras se espera al proveedor
        try:
            res = en.responder(caso, c["sistema"], c["cliente"], niveles, previos, texto, integrantes, quien=yo, conocidos=ya)
        except Exception as ex:
            if not isinstance(ex, en.FalloIA):
                app.logger.exception("Falló una respuesta de la cita %s", cid)
            else:
                app.logger.warning("Cita %s sin respuesta: %s", cid, ex)
            with p._con().transaction():
                p.q("UPDATE sim.mensajes SET estado = 'fallido' WHERE id = %s", mid)
                p.q("UPDATE sim.citas SET ocupada = NULL, cierre = least(cierre + make_interval(secs => %s), fin + %s) WHERE id = %s",
                    time.perf_counter() - inicio, MARGEN_FALLA, cid)
            p._con().commit()
            return redirect(f"../{cid}" + ("?" + urlencode({"quien": habla(c)}) if practica(c) else ""))
        with p._con().transaction():
            # Si otra petición dio por perdida esta (caducó), no se guarda una respuesta fuera de lugar.
            if p.q("UPDATE sim.mensajes SET estado = 'listo', clase = %s WHERE id = %s AND estado = 'pendiente' RETURNING id", res["clase"], mid):
                p.q("INSERT INTO sim.mensajes (cita_id, de, texto) VALUES (%s, 'cliente', %s)", cid, res["texto"])
                for hecho, nivel in res["hechos"]:
                    p.q("INSERT INTO sim.hechos_obtenidos (cita_id, hecho, nivel, mensaje_id) VALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHING", cid, hecho, nivel, mid)
                p.q("UPDATE sim.citas SET ocupada = NULL WHERE id = %s", cid)
        p._con().commit()
        return redirect(f"../{cid}" + ("?" + urlencode({"quien": habla(c)}) if practica(c) else ""))

    @app.post("/entrevistas/<int:cid>/terminar")
    def cita_terminar(cid):
        c = cita_o_404(cid, del_equipo=True)
        if en.estado(c) == "en_curso" and request.form.get("confirmar") == "1":
            p.ejecutar("UPDATE sim.citas SET cerrada = now() WHERE id = %s AND cerrada IS NULL", cid)
            p.auditar("cita_terminada", f"cita {cid}")
            p.avisar("Entrevista terminada.")
        return redirect("../" + str(cid))

    @app.post("/entrevistas/<int:cid>/cancelar")
    def cita_cancelar(cid):
        if personal():
            p.solo_admin()
        c = cita_o_404(cid)
        horas = en.reglas(cfg())["horas_cancelar"]
        if en.estado(c) != "programada":
            p.avisar("Esa cita ya no se puede cancelar.", "bad")
        elif not personal() and c["inicio"] - c["ahora"] < dt.timedelta(hours=horas):
            p.avisar(f"Solo se puede cancelar hasta {horas} horas antes. Escríbanle al profesor.", "bad")
        else:
            p.ejecutar("UPDATE sim.citas SET cancelada = now() WHERE id = %s", cid)
            p.auditar("cita_cancelada", f"cita {cid}: {c['clase']} {c['codigo']}, {c['inicio']:%Y-%m-%d %H:%M}")
            p.avisar("Cita cancelada. La hora quedó libre.")
        return redirect("../" + str(cid))

    # ------------------------------------------------------------ seguimiento del profesor
    def obtenido(equipo: int) -> list[dict]:
        return p.q("""SELECT h.hecho, h.nivel, h.cita_id, c.cliente FROM sim.hechos_obtenidos h JOIN sim.citas c ON c.id = h.cita_id
                      WHERE c.equipo_id = %s ORDER BY h.mensaje_id""", equipo)

    def cotejos(equipo: int) -> list[dict]:
        """Los requisitos comparados de las actas vigentes de un equipo."""
        return [x for a in co.actas_vigentes(p._con(), equipo) for x in a["cotejo"] or []]

    def historias(equipo: int) -> list[dict]:
        return p.q("SELECT * FROM sim.historias WHERE equipo_id = %s ORDER BY numero DESC", equipo)

    @app.get("/simulador")
    def simulador():
        c, r = cfg_vista(), p.raiz()
        periodo, regla = str(c["periodo"]), en.reglas(c)
        caso = paginas_caso.publicado(periodo)
        equipos = p.q("SELECT * FROM sim.equipos WHERE periodo = %s AND activo ORDER BY clase, length(codigo), codigo", periodo)
        todas = citas("WHERE c.periodo = %s", periodo)
        filas, semanas = [], []
        for e in equipos:
            suyas = [x for x in todas if x["equipo_id"] == e["id"]]
            hechos = [h for h in hechos_de(caso, e["sistema"]) if h["importancia"] == "esencial"] if caso else []
            niveles, acta, historia = niveles_de(obtenido(e["id"])), co.mejor(cotejos(e["id"])), co.mejor(historias(e["id"]))
            ok, medio = (sum(niveles.get(h["id"]) == n for h in hechos) for n in ("obtenido", "mencionado"))
            est = [en.estado(x) for x in suyas]
            hablaron = {x["cliente"] for x in suyas if en.estado(x) in ("realizada", "en_curso") and x["respondidas"]}
            filas.append([f'<a href="{r}simulador/{e["id"]}"><b>{E(e["clase"])} · {E(e["codigo"])}</b></a>', E(nombre_sistema(caso, e["sistema"]) or "sin asignar"),
                          str(est.count("realizada")), str(est.count("no_asistio")), f'{len(hablaron)} de {len(caso["clientes"]) if caso else 0}',
                          f"{ok} de {len(hechos)}", str(medio), f'{sum(x["acta_entregada"] for x in suyas)} de {est.count("realizada")}',
                          str(sum(acta.get(h["id"]) == "completo" for h in hechos)), str(sum(historia.get(h["id"]) == "completo" for h in hechos))])
            por_semana = {}
            for x in suyas:
                n = en.semana(regla, x["inicio"].date())
                if n and en.estado(x) in ("realizada", "en_curso", "programada"):
                    por_semana[n] = por_semana.get(n, 0) + 1
            semanas.append([f'<b>{E(e["codigo"])}</b>'] + [str(por_semana.get(n, "·")) for n in range(1, regla["semanas"] + 1)])
        ahora = [[_fecha(x["inicio"]), f'{E(x["clase"])} · {E(x["codigo"])}', E(_nombre_cliente(caso, x["cliente"])), E(_nombre_modulo(caso, x["sistema"], x["modulo"])), _chip(x),
                  f'<a href="{r}entrevistas/{x["id"]}">{"Observar" if en.estado(x) == "en_curso" else "Abrir"}</a>'] for x in todas if en.estado(x) in ("en_curso", "programada")]
        avisos = []
        if not caso:
            avisos.append("No hay un caso publicado en este período: los equipos no pueden reservar.")
        if not en.DeepSeek().disponible:
            avisos.append("El portal no tiene la clave del servicio de IA (DEEPSEEK_API_KEY): los equipos pueden reservar, pero los clientes no responderán.")
        if not regla["inicio"]:
            avisos.append("Falta la fecha de inicio del proyecto: sin ella no se numeran las semanas. Se define abajo, en «Reglas».")
        campos = "".join(f'<div><label for="s_{k}">{E(t)}</label><input id="s_{k}" type="number" name="{k}" min="{en.LIMITES[k][0]}" max="{en.LIMITES[k][1]}" value="{regla[k]}" required></div>'
                         for k, t in ROTULOS.items())
        formulario = f"""<h2>Reglas</h2><div class="card"><form method="post" action="{r}simulador/reglas" class="f">{p.campo_csrf()}<div class="campos">
<div><label for="s_inicio">Primera semana (cualquier día)</label><input id="s_inicio" type="date" name="inicio" value="{E(str(regla["inicio"]))}"></div>{campos}</div>
<div><button class="btn">Guardar reglas</button> <span class="mut" style="font-size:13px">Las citas ya reservadas no cambian.</span></div></form></div>""" if p.es_admin() and not g.get("periodo_visto") else ""
        cuerpo = (_hero(f"Período {E(periodo)}", "Entrevistas", "Qué ha preguntado cada equipo y qué obtuvo de los clientes simulados.")
                  + "".join(f'<div class="aviso" style="margin-bottom:10px">{E(x)}</div>' for x in avisos) + "<h2>Equipos</h2>"
                  + _tabla(["Equipo", "Sistema", "Realizadas", "Sin asistir", "Clientes consultados", "Esenciales obtenidos", "Mencionados sin aclarar", "Actas", "Esenciales en actas", "En historias"], filas, {2, 3, 4, 5, 6, 7, 8, 9})
                  + (f'<h2>Entrevistas por semana</h2>' + _tabla(["Equipo"] + [str(n) for n in range(1, regla["semanas"] + 1)], semanas, set(range(1, regla["semanas"] + 1)))
                     + f'<p class="mut">Semanas 1 a {regla["semanas_contexto"]}: contexto. Desde la {regla["semanas_contexto"] + 1}: requerimientos por módulo.</p>' if regla["inicio"] and equipos else "")
                  + "<h2>En curso y próximas</h2>" + (_tabla(["Cuándo", "Equipo", "Cliente", "Tema", "Estado", ""], ahora) if ahora else '<p class="mut">No hay citas pendientes.</p>') + formulario)
        return p.responder("Entrevistas", cuerpo, "simulador")

    @app.post("/simulador/reglas")
    def simulador_reglas():
        p.solo_admin()
        c, f = configuracion.sin_rubricas(cfg()), request.form
        c["simulador"] = {"inicio": f.get("inicio", "").strip(), **{k: int(f[k]) if f.get(k, "").isdecimal() else f.get(k) for k in en.LIMITES}}
        errores = configuracion.validar_curso(c)
        if errores:
            p.avisar("No se guardó: " + E(" ".join(errores)), "bad")
        else:
            configuracion.guardar(p._con(), "curso", c, g.usuario["login"])
            p.auditar("cambio_config", "reglas de las entrevistas")
            p.avisar("Reglas guardadas.")
        return redirect("../simulador")

    @app.get("/simulador/<int:eid>")
    def simulador_equipo(eid):
        e, r = (p.q("SELECT * FROM sim.equipos WHERE id = %s", eid) or abort(404))[0], p.raiz()
        caso, sistema = contexto(e)
        suyas, logros = citas("WHERE c.equipo_id = %s", eid), obtenido(eid)
        actas, hus = co.actas_vigentes(p._con(), eid), historias(eid)
        escritos = [(a, n, a["contenido"]["requisitos"][n], x) for a in actas for n, x in enumerate(a["cotejo"] or [])]
        en_acta, en_hu = co.mejor([x for *_, x in escritos]), co.mejor(hus)
        niveles = niveles_de(logros)
        hechos = hechos_de(caso, e["sistema"]) if caso else []
        esenciales = [h for h in hechos if h["importancia"] == "esencial"]
        bloques = []
        for m in (sistema["modulos"] if sistema else []) + [{"id": "", "nombre": "Todo el sistema", "tipo": ""}]:
            grupo = [h for h in hechos if h["modulo"] == m["id"]]
            if not grupo:
                continue
            filas = []
            for h in grupo:
                clase, texto = NIVELES[niveles.get(h["id"])]
                quien = dict.fromkeys(f'<a href="{r}simulador/citas/{a["cita_id"]}/acta#q{n + 1}">acta {a["inicio"]:%d/%m}</a>' for a, n, _, x in escritos if any(y["id"] == h["id"] for y in x["hechos"]))
                cuales = [f'<a href="https://github.com/{E(e["repo"])}/issues/{x["numero"]}">#{x["numero"]}</a>' for x in hus if any(y["id"] == h["id"] for y in x["hechos"])]
                raro = '<br><span class="chip warn">sin obtenerlo en entrevista</span>' if h["id"] in en_acta and niveles.get(h["id"]) != "obtenido" else ""
                origen = dict.fromkeys((x["cita_id"], x["cliente"]) for x in logros if x["hecho"] == h["id"])
                filas.append([f'{E(h["id"])}{" <b>*</b>" if h["importancia"] == "esencial" else ""}', E(TIPOS[h["tipo"]]) + (f'<br><span class="mut">{E(CALIDADES[h["calidad"]])}</span>' if h["calidad"] else ""),
                              E(h["referencia"]), E(", ".join(_nombre_cliente(caso, x) for x in h["clientes"])), f'<span class="chip {clase}">{texto}</span>',
                              "<br>".join(f'<a href="{r}entrevistas/{a}">{E(_nombre_cliente(caso, b))}</a>' for a, b in origen) or "—",
                              f'{chip_nivel(en_acta.get(h["id"]))}<br>{" ".join(quien)}{raro}' if h["id"] in en_acta else "—",
                              f'{chip_nivel(en_hu.get(h["id"]))}<br>{" ".join(cuales)}' if h["id"] in en_hu else "—"])
            n, na, nh = (sum(d.get(h["id"]) == v for h in grupo) for d, v in ((niveles, "obtenido"), (en_acta, "completo"), (en_hu, "completo")))
            bloques.append(f'<details{" open" if m["tipo"] == "fijo" else ""} style="margin:10px 0"><summary>{E(m["id"])} {E(m["nombre"])} · {len(grupo)} hechos: {n} obtenidos, {na} en actas, {nh} en historias</summary>'
                           + _tabla(["Hecho", "Tipo", "Requisito de referencia", "Quién lo sabe", "Entrevista", "Lo contó", "Acta", "Historia"], filas) + "</details>")
        regla = en.reglas(cfg_vista())
        inventados = [[f'<a href="{r}simulador/citas/{a["cita_id"]}/acta#q{n + 1}">{a["inicio"]:%d/%m} · {n + 1}</a>', E(q["texto"]), E(x["nota"]) or "—"] for a, n, q, x in escritos if x["respaldo"] is False]
        suyos_nf = [q for _, _, q, _ in escritos if q["tipo"] == "no_funcional"]
        filas_hu = [[f'<a href="https://github.com/{E(e["repo"])}/issues/{x["numero"]}">#{x["numero"]}</a>', E(x["titulo"]),
                     " ".join(f'<span class="chip {co.NIVELES[y["nivel"]][0]}">{E(y["id"])} · {co.NIVELES[y["nivel"]][1]}</span>' for y in x["hechos"]) or '<span class="chip neu">ningún hecho del caso</span>',
                     E(x["nota"]) or "—", formulario_hechos(f'{r}simulador/{eid}/historias/{x["numero"]}', x["hechos"]) if p.es_admin() else ("profesor" if x["por"] != "ia" else "IA")] for x in hus]
        ultima = max((x["revisada"] for x in hus), default=None)
        contradicciones = [(h, h["contradice"]) for h in hechos if h["contradice"]]
        vistas = sum(niveles.get(h["id"]) == "obtenido" and niveles.get(o) == "obtenido" for h, o in contradicciones)
        nf = [h for h in hechos if h["tipo"] == "no_funcional"]
        personas = p.q("""SELECT coalesce(u.nombre, x.login) AS nombre, count(*) AS n, count(DISTINCT m.cita_id) AS citas,
                          count(*) FILTER (WHERE m.clase = 'seguimiento') AS seguimiento, count(*) FILTER (WHERE m.clase = 'abierta') AS abiertas, count(*) FILTER (WHERE m.clase = 'indebida') AS indebidas,
                          count(*) FILTER (WHERE EXISTS (SELECT 1 FROM sim.hechos_obtenidos h WHERE h.mensaje_id = m.id AND h.nivel = 'obtenido')) AS utiles
                          FROM (SELECT login FROM sim.integrantes WHERE equipo_id = %s UNION SELECT m.login FROM sim.mensajes m JOIN sim.citas c ON c.id = m.cita_id WHERE c.equipo_id = %s AND m.de = 'equipo') x
                          LEFT JOIN portal.usuarios u ON u.login = x.login
                          LEFT JOIN (sim.mensajes m JOIN sim.citas c ON c.id = m.cita_id AND c.equipo_id = %s) ON m.login = x.login AND m.estado = 'listo'
                          GROUP BY 1 ORDER BY 1""", eid, eid, eid)
        cuerpo = (_hero(f'<a href="{r}pruebas/grupos/{eid}">Volver a actuar como el grupo</a>' if practica(e) else f'<a href="{r}simulador">Entrevistas</a> · período {E(e["periodo"])}', f'{E(e["clase"])} · {E(e["codigo"])}', E(nombre_sistema(caso, e["sistema"]) or "Sin sistema asignado"))
                  + _kpis([(f'{sum(niveles.get(h["id"]) == "obtenido" for h in esenciales)} / {len(esenciales)}', "Esenciales obtenidos"), (str(sum(v == "mencionado" for v in niveles.values())), "Mencionados sin aclarar"),
                           (str(sum(en_acta.get(h["id"]) == "completo" for h in esenciales)), "Esenciales bien registrados en actas"), (str(sum(en_hu.get(h["id"]) == "completo" for h in esenciales)), "Esenciales en historias"),
                           (f'{sum(niveles.get(h["id"]) == "obtenido" for h in nf)} / {len(nf)}', "No funcionales obtenidos"), (f"{vistas} / {len(contradicciones)}", "Contradicciones: oyeron las dos partes")])
                  + "<h2>Citas</h2>" + _tabla(["Cuándo", "Cliente", "Tema", "Objetivo", "Preguntas", "Estado", "Acta", ""], [[_fecha(x["inicio"]), E(_nombre_cliente(caso, x["cliente"])), E(_nombre_modulo(caso, x["sistema"], x["modulo"])),
                                               E(x["objetivo"]), str(x["respondidas"]), _chip(x),
                                               f'<a href="{r}simulador/citas/{x["id"]}/acta">{chip_acta(x, regla)}</a>' if chip_acta(x, regla) else "—", f'<a href="{r}entrevistas/{x["id"]}">Abrir</a>'] for x in reversed(suyas)], {4})
                  + "<h2>Participación</h2>" + _tabla(["Estudiante", "Citas en que preguntó", "Preguntas", "Abiertas", "De seguimiento", "Con las que obtuvo algo", "Intentos de manipulación"],
                                                      [[E(x["nombre"]), str(x["citas"]), str(x["n"] if x["citas"] else 0), str(x["abiertas"]), str(x["seguimiento"]), str(x["utiles"]), f'<span class="chip bad">{x["indebidas"]}</span>' if x["indebidas"] else "0"] for x in personas], {1, 2, 3, 4, 5, 6})
                  + ('<h2>Escrito sin respaldo</h2><p class="mut">Requisitos del acta para los que no se encontró nada en la entrevista.</p>' + _tabla(["Acta", "Requisito", "Nota"], inventados) if inventados else "")
                  + (f'<p class="mut">Requisitos no funcionales escritos: {len(suyos_nf)}; con una medida: {sum(bool(co.medible(q)) for q in suyos_nf)}.</p>' if escritos else "")
                  + '<h2 id="historias">Historias de usuario</h2>' + ('<p class="mut">Un grupo de práctica no tiene repo en GitHub.</p>' if practica(e) else f'<form method="post" action="{r}simulador/{eid}/historias" style="margin-bottom:10px">{p.campo_csrf()}<button class="btn peq">Actualizar desde GitHub</button> '
                     f'<span class="mut">Lee las historias del repo y compara las nuevas o cambiadas. Puede tardar un minuto.{f" Última comparación: {ultima:%d/%m %H:%M}." if ultima else ""}</span></form>' if p.es_admin() else "")
                  + lista_hechos(hechos) + (_tabla(["Historia", "Título", "Recoge", "Nota", "Corregir"], filas_hu) if hus else '<p class="mut">Todavía no se han comparado.</p>')
                  + '<h2>Qué han descubierto</h2><p class="mut">El asterisco marca los hechos esenciales. «Mencionado sin aclarar»: recibieron la respuesta vaga y no repreguntaron.</p>'
                  + ("".join(bloques) or '<p class="mut">El equipo no tiene un sistema del caso publicado.</p>'))
        return p.responder(f'Entrevistas {e["codigo"]}', cuerpo, "simulador")

    @app.post("/simulador/<int:eid>/historias")
    def historias_actualizar(eid):
        p.solo_admin()
        e = (p.q("SELECT * FROM sim.equipos WHERE id = %s", eid) or abort(404))[0]
        if practica(e):
            abort(404)
        try:
            n = co.actualizar_historias(p._con(), e, cfg())
            p.auditar("historias_comparadas", f"{e['clase']} {e['codigo']}: {n['total']}")
            p.avisar(f"Historias en GitHub: {n['total']}. Se compararon {n['comparadas']}.")
        except (co.Fallo, GitHubError) as ex:
            p._con().rollback()
            p.avisar(f"No se pudo comparar: {E(str(ex))}", "bad")
        return redirect(f"../{eid}#historias")

    @app.post("/simulador/<int:eid>/historias/<int:numero>")
    def historia_corregir(eid, numero):
        p.solo_admin()
        e = (p.q("SELECT * FROM sim.equipos WHERE id = %s", eid) or abort(404))[0]
        hechos, error = leer_hechos({h["id"] for h in hechos_de(contexto(e)[0] or {"hechos": []}, e["sistema"])})
        if error:
            p.avisar(E(error), "bad")
        elif p.ejecutar("UPDATE sim.historias SET hechos = %s::jsonb, por = %s, revisada = now() WHERE equipo_id = %s AND numero = %s RETURNING numero",
                        json.dumps(hechos), g.usuario["login"], eid, numero):
            p.auditar("historia_corregida", f"{e['clase']} {e['codigo']} #{numero}")
            p.avisar("Corrección guardada.")
        return redirect(f"../../{eid}#historias")

    @app.post("/simulador/citas/<int:cid>/devolver")
    def simulador_devolver(cid):
        p.solo_admin()
        c = cita_o_404(cid)
        p.ejecutar("UPDATE sim.citas SET devuelta = true WHERE id = %s", cid)
        p.auditar("cita_devuelta", f"cita {cid}: {c['clase']} {c['codigo']}")
        p.avisar("Cupo devuelto.")
        return redirect(f"../../../entrevistas/{cid}")
