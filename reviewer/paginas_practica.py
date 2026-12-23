"""Grupos de práctica: el profesor recorre lo mismo que un equipo, sin reservar.

Un grupo de práctica es un equipo del simulador guardado en un período aparte («2630 · práctica»). Así usa las mismas
páginas que los equipos (sala, acta, comparación y matriz), pero ninguna lista, cupo u horario del período real lo ve.
Sus integrantes son inventados y no tienen cuenta: el profesor elige quién habla en cada mensaje.
"""
from __future__ import annotations

import json

from flask import abort, g, redirect, request

from . import entrevista as en, paginas_caso, portal as p
from .caso import PRACTICA, nombre_sistema
from .paginas_entrevista import _chip, _fecha, _nombre_cliente, _nombre_modulo, citas
from .sitio import E, _hero, _tabla


def tarjeta(caso: dict | None, periodo: str) -> str:
    """Para la página «Pruebas»: crear un grupo de práctica o volver a uno."""
    r = p.raiz()
    if not caso:
        return f'<h2>Actuar como un grupo</h2><div class="aviso">Primero <a href="{r}casos">publique el caso</a>: los grupos usan la versión publicada.</div>'
    grupos = p.q("""SELECT e.*, (SELECT count(*) FROM sim.citas c WHERE c.equipo_id = e.id) AS n FROM sim.equipos e WHERE periodo = %s ORDER BY id DESC""", periodo + PRACTICA)
    filas = [[f'<a href="{r}pruebas/grupos/{e["id"]}"><b>{E(e["codigo"])}</b></a>', E(nombre_sistema(caso, e["sistema"]) or e["sistema"]), str(e["n"]), f'{e["creado"]:%d/%m/%Y}',
              f'<a href="{r}pruebas/grupos/{e["id"]}">Entrar</a>'] for e in grupos]
    return f"""<h2>Actuar como un grupo</h2><div class="card"><p>Haga todo lo que hace un equipo: entrevistas, acta y corrección. No tiene que reservar horario.</p>
<form method="post" action="{r}pruebas/grupos" class="f">{p.campo_csrf()}<div class="campos">{paginas_caso._seleccion("sistema", {s["id"]: f'{s["id"]} · {s["nombre"]}' for s in caso["sistemas"]}, "", "Sistema del grupo")}</div>
<div><button class="btn">Crear un grupo de práctica</button></div></form></div>""" + ("<br>" + _tabla(["Grupo", "Sistema", "Entrevistas", "Creado", ""], filas, {2}) if filas else "")


def registrar(app, cfg) -> None:
    def grupo_o_404(eid: int) -> dict:
        p.solo_admin()
        return next((e for e in p.q("SELECT * FROM sim.equipos WHERE id = %s", eid) if e["periodo"].endswith(PRACTICA)), None) or abort(404)

    @app.post("/pruebas/grupos")
    def practica_crear():
        p.solo_admin()
        periodo, sistema = str(cfg()["periodo"]), request.form.get("sistema", "")
        if sistema not in {s["id"] for s in (paginas_caso.publicado(periodo) or {"sistemas": []})["sistemas"]}:
            abort(400)
        periodo += PRACTICA
        with p._con().transaction():
            p.q("SELECT pg_advisory_xact_lock(424248)")
            n = p.q("SELECT coalesce(max(substr(codigo, 2)::int), 0) + 1 AS n FROM sim.equipos WHERE periodo = %s", periodo)[0]["n"]
            eid = p.q("INSERT INTO sim.equipos (periodo, clase, codigo, repo, sistema) VALUES (%s, 'Práctica', %s, %s, %s) RETURNING id",
                      periodo, f"P{n}", f"{periodo} P{n}", sistema)[0]["id"]
        p._con().commit()
        p.auditar("practica_creada", f"P{n}")
        return redirect(f"grupos/{eid}")

    @app.route("/pruebas/grupos/<int:eid>", methods=["GET", "POST"])
    def practica(eid):
        """Lo que un equipo ve en «Entrevistas», con «Entrar ahora» en lugar de la agenda."""
        e, r = grupo_o_404(eid), p.raiz()
        caso = paginas_caso.publicado(e["periodo"])
        sistema = next((s for s in (caso or {}).get("sistemas", []) if s["id"] == e["sistema"]), None)
        if not sistema:
            return p.responder("Práctica", _hero(f'<a href="{r}pruebas">Pruebas</a>', f'Grupo {E(e["codigo"])}')
                               + '<div class="aviso">El caso publicado ya no tiene el sistema de este grupo. Cree otro grupo de práctica.</div>', "pruebas")
        if request.method == "POST":
            f = request.form
            cliente = next((c for c in caso["clientes"] if c["id"] == f.get("cliente")), None)
            modulo = f.get("modulo", "")
            if cliente is None or modulo and modulo not in {m["id"] for m in sistema["modulos"]}:
                abort(400)
            preguntas = [x.strip() for x in f.get("preguntas", "")[:6000].splitlines() if x.strip()]
            nueva = p.ejecutar("""INSERT INTO sim.citas (equipo_id, periodo, sistema, cliente, modulo, inicio, fin, cierre, objetivo, preguntas, creada_por)
                                  VALUES (%s, %s, %s, %s, %s, now(), now() + make_interval(mins => %s), now() + make_interval(mins => %s), %s, %s::jsonb, %s) RETURNING id""",
                               eid, e["periodo"], e["sistema"], cliente["id"], modulo, cliente["duracion"], cliente["duracion"],
                               f.get("objetivo", "").strip()[:500] or "Práctica del profesor", json.dumps(preguntas, ensure_ascii=False), g.usuario["login"])[0]["id"]
            return redirect(f"../../entrevistas/{nueva}")
        lista = citas("WHERE c.equipo_id = %s", eid)
        filas = []
        for x in reversed(lista):
            est = en.estado(x)
            acta = "—" if est != "realizada" else f'<a href="{r}entrevistas/{x["id"]}/acta">{"Ver el acta" if x["acta_entregada"] else "Seguir el acta" if x["actas"] else "Escribir el acta"}</a>'
            filas.append([_fecha(x["inicio"]), E(_nombre_cliente(caso, x["cliente"])), E(_nombre_modulo(caso, x["sistema"], x["modulo"])), str(x["respondidas"]), _chip(x), acta,
                          f'<a href="{r}entrevistas/{x["id"]}">{"Volver a entrar" if est == "en_curso" else "Abrir"}</a>'])
        gente = "".join(f"<li><b>{E(n)}</b> · {E(rol)}</li>" for n, rol in en.PRACTICANTES.items())
        aviso = "" if en.DeepSeek().disponible else '<div class="aviso" style="margin-bottom:14px">Falta la clave del servicio de IA (DEEPSEEK_API_KEY): el cliente no podrá responder.</div>'
        cuerpo = (_hero(f'<a href="{r}pruebas">Pruebas</a> · grupo de práctica', f'Grupo {E(e["codigo"])}', f'{E(sistema["nombre"])} · usted actúa como el equipo. Los equipos reales no ven nada de esto.')
                  + aviso + f"""<div class="g2"><div class="card"><h3>Entrevistar ahora</h3><form method="post" action="{r}pruebas/grupos/{eid}" class="f">{p.campo_csrf()}
{paginas_caso._seleccion("cliente", {c["id"]: f'{c["nombre"]} · {c["cargo"]}' for c in caso["clientes"]}, "", "Con quién")}
{paginas_caso._seleccion("modulo", {"": "Contexto general", **{m["id"]: m["nombre"] for m in sistema["modulos"]}}, "", "Tema principal")}
<div><label for="ob">Objetivo (opcional aquí; los equipos deben escribirlo)</label><input id="ob" type="text" name="objetivo" maxlength="500"></div>
<div><label for="pr">Preguntas preparadas, una por línea (opcional aquí)</label><textarea id="pr" name="preguntas" maxlength="6000" style="min-height:90px;font-family:inherit"></textarea></div>
<div><button class="btn">Entrar ahora</button></div></form></div>
<div class="card"><h3>Su equipo inventado</h3><ul class="lst">{gente}</ul><p class="mut">En la sala usted elige quién habla en cada mensaje. El cliente no los conoce hasta que se presentan.</p>
<h3>Lo que ve el profesor</h3><p>Cuando entregue un acta, revise aquí cómo la comparó la IA y qué descubrió el grupo.</p><a class="btn sec peq" href="{r}simulador/{eid}">Ver este grupo como profesor</a></div></div>"""
                  + "<h2>Entrevistas del grupo</h2>" + (_tabla(["Cuándo", "Cliente", "Tema", "Preguntas", "Estado", "Acta", ""], filas, {3}) if filas else '<p class="mut">Todavía no hay ninguna.</p>')
                  + f"""<details style="margin-top:18px"><summary>Borrar este grupo de práctica</summary><form method="post" action="{r}pruebas/grupos/{eid}/borrar" class="card">{p.campo_csrf()}
<label><input type="checkbox" name="confirmar" value="1" required> Se borran sus entrevistas y actas, y no se pueden recuperar</label><p style="margin-top:10px"><button class="btn peligro peq">Borrar el grupo</button></p></form></details>""")
        return p.responder("Práctica", cuerpo, "pruebas")

    @app.post("/pruebas/grupos/<int:eid>/borrar")
    def practica_borrar(eid):
        e = grupo_o_404(eid)
        if request.form.get("confirmar") != "1":
            return redirect(f"../{eid}")
        with p._con().transaction():
            for tabla in ("hechos_obtenidos", "actas", "asistencias", "mensajes"):
                p.q(f"DELETE FROM sim.{tabla} WHERE cita_id IN (SELECT id FROM sim.citas WHERE equipo_id = %s) RETURNING 1", eid)
            p.q("DELETE FROM sim.citas WHERE equipo_id = %s RETURNING 1", eid)
            p.q("DELETE FROM sim.equipos WHERE id = %s RETURNING 1", eid)
        p._con().commit()
        p.auditar("practica_borrada", e["codigo"])
        p.avisar("Grupo de práctica borrado.")
        return redirect("../../../pruebas")
