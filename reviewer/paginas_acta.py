"""Acta de la entrevista: la escribe el equipo y el personal del curso la compara con el caso.

El sistema no redacta ni sugiere nada del acta: escribirla es el ejercicio. El resultado de la comparación contiene
las soluciones, así que solo existe en la página del personal (`acta_revision`), nunca en la del equipo (`acta`).
"""
from __future__ import annotations

import json

from flask import abort, g, redirect, request

from . import comprension as co, entrevista as en, paginas_caso, portal as p
from .caso import hechos_de
from .paginas_entrevista import _fecha, _nombre_cliente, _nombre_modulo, chip_acta, citas, como_grupo, formulario_hechos, leer_hechos, lista_hechos
from .sitio import E, _hero, _kpis

FILAS_LIBRES = 4
RESPALDOS = {True: ("ok", "respaldado"), False: ("bad", "sin respaldo en la entrevista"), None: ("warn", "respaldo por verificar")}
COTEJO = {"": ("neu", "sin comparar"), "pendiente": ("neu", "en cola para comparar"), "en_curso": ("neu", "comparándose"),
          "listo": ("ok", "comparada"), "fallido": ("bad", "no se pudo comparar")}


def _parrafo(texto: str) -> str:
    return E(texto).replace("\n", "<br>") or "—"


def _requisitos(acta: dict) -> str:
    return "".join(f'<div class="card" style="margin-bottom:10px"><b>{n}. {co.TIPOS[x["tipo"]]}</b><p>{_parrafo(x["texto"])}</p><p class="mut">El cliente dijo: {_parrafo(x["sustento"])}</p></div>'
                   for n, x in enumerate(acta["requisitos"], 1))


def _resto(acta: dict) -> str:
    return (f'<div class="card"><h3>Contradicciones que encontraron</h3><p>{_parrafo(acta["contradicciones"])}</p>'
            f'<h3>Qué quedó por aclarar</h3><p>{_parrafo(acta["pendientes"])}</p></div>')


def registrar(app, cfg) -> None:
    def versiones(cid: int) -> list[dict]:
        return p.q("""SELECT a.*, a.entregada::timestamp AS entregada_local, coalesce(u.nombre, a.entregada_por) AS quien
                      FROM sim.actas a LEFT JOIN portal.usuarios u ON u.login = a.entregada_por WHERE cita_id = %s ORDER BY version DESC""", cid)

    # ------------------------------------------------------------ el equipo escribe
    @app.route("/entrevistas/<int:cid>/acta", methods=["GET", "POST"])
    def acta(cid):
        c = (citas("WHERE c.id = %s", cid) or abort(404))[0]
        actua = como_grupo(c)
        if g.usuario["rol"] in p.PERSONAL and not actua:
            return redirect(f"../../simulador/citas/{cid}/acta")
        if not actua and not p.q("""SELECT 1 FROM sim.integrantes i JOIN sim.equipos e ON e.id = i.equipo_id
                      WHERE i.login = %s AND i.periodo = %s AND e.id = %s AND e.activo""", g.usuario["login"], str(cfg()["periodo"]), c["equipo_id"]):
            p.denegar(404)
        if en.estado(c) != "realizada":
            p.avisar("El acta se escribe cuando termina la entrevista.", "bad")
            return redirect(f"../{cid}")
        regla, filas = en.reglas(cfg()), versiones(cid)
        ultima = filas[0] if filas else None
        vencida = c["ahora"] > co.limite(c, regla)
        corregible = bool(ultima and ultima["entregada"] and (ultima["reabierta"] or not vencida))
        contenido, errores, guardado = (ultima or {}).get("contenido") or co.VACIA, [], False
        rev = 0 if ultima is None else ultima["rev"]
        if request.method == "POST":
            accion = request.form.get("accion")
            if accion == "corregir":
                if corregible:
                    p.ejecutar("""INSERT INTO sim.actas (cita_id, version, contenido, guardada_por, reabierta) VALUES (%s, %s, %s::jsonb, %s, %s)
                                  ON CONFLICT DO NOTHING""", cid, ultima["version"] + 1, json.dumps(ultima["contenido"], ensure_ascii=False), g.usuario["login"], ultima["reabierta"])
                return redirect("acta")
            contenido = co.leer_formulario(request.form)
            errores = co.faltas(contenido) if accion == "entregar" else []
            motivo = guardar(cid, contenido, request.form.get("rev", ""), accion == "entregar" and not errores, vencida)
            guardado = not motivo
            if motivo:
                errores = [motivo]
            elif not errores:
                p.avisar("Acta entregada." if accion == "entregar" else "Borrador guardado.")
                return redirect("acta")
            ultima = versiones(cid)[0]
            rev = ultima["rev"]
        return editor(c, regla, ultima, contenido, rev, errores, corregible, vencida, guardado)

    def guardar(cid: int, contenido: dict, rev: str, entregar: bool, vencida: bool) -> str:
        """Guarda el borrador y, si corresponde, lo entrega. Devuelve el motivo si no se pudo."""
        datos, yo = json.dumps(contenido, ensure_ascii=False), g.usuario["login"]
        with p._con().transaction():
            p.q("SELECT id FROM sim.citas WHERE id = %s FOR UPDATE", cid)
            f = p.q("SELECT * FROM sim.actas WHERE cita_id = %s ORDER BY version DESC LIMIT 1", cid)
            if f and f[0]["entregada"]:
                return "Alguien de su equipo ya entregó el acta: lo que acaba de escribir no quedó guardado."
            if rev != str(f[0]["rev"] if f else 0):
                return ("Otra persona de su equipo guardó cambios mientras usted escribía. Lo suyo sigue aquí, sin guardar: "
                        "abra el acta en otra pestaña, copie lo que le haga falta y vuelva a guardar. Se conservará esta versión.")
            if not f:
                f = p.q("INSERT INTO sim.actas (cita_id, version, contenido, guardada_por) VALUES (%s, 1, %s::jsonb, %s) RETURNING *", cid, datos, yo)
            p.q("UPDATE sim.actas SET contenido = %s::jsonb, rev = rev + 1, guardada = now(), guardada_por = %s WHERE id = %s", datos, yo, f[0]["id"])
            if entregar:
                p.q("""UPDATE sim.actas SET entregada = now(), entregada_por = %s, tarde = %s AND NOT reabierta, reabierta = false, cotejo_estado = 'pendiente'
                       WHERE id = %s""", yo, vencida, f[0]["id"])
        p._con().commit()
        if entregar:
            p.auditar("acta_entregada", f"cita {cid}, versión {f[0]['version']}")
        return ""

    def editor(c, regla, ultima, contenido, rev, errores, corregible, vencida, guardado):
        r, caso = p.raiz(), paginas_caso.publicado(c["periodo"])
        actua = como_grupo(c)
        activo = "pruebas" if actua else "entrevistas"
        inicio = f'<a href="{r}pruebas/grupos/{c["equipo_id"]}">Práctica · grupo {E(c["codigo"])}</a>' if actua else f'<a href="{r}entrevistas">Entrevistas</a>'
        hero = _hero(f'{inicio} · <a href="{r}entrevistas/{c["id"]}">{E(_nombre_cliente(caso, c["cliente"]))}</a>', "Acta",
                     f'{_fecha(c["inicio"])} · {E(_nombre_modulo(caso, c["sistema"], c["modulo"]))} · {chip_acta(c, regla)}')
        if actua:
            hero += (f'<p class="mut">Usted actúa como el equipo. '
                     + (f'<a href="{r}simulador/citas/{c["id"]}/acta">Ver cómo la comparó la IA</a>' if ultima and c["acta_entregada"] else "Al entregarla podrá ver cómo la compara la IA.") + "</p>")
        marco = f'<iframe title="Conversación" src="{r}entrevistas/{c["id"]}/conversacion" style="width:100%;height:70vh;border:1px solid var(--bd);border-radius:12px;background:var(--card)"></iframe>'
        if ultima and ultima["entregada"]:
            corregir = (f'<form method="post" style="margin-top:14px">{p.campo_csrf()}<button class="btn sec peq" name="accion" value="corregir">Corregir y volver a entregar</button> '
                        f'<span class="mut">{"El profesor les permitió corregirla." if ultima["reabierta"] else "Pueden hacerlo hasta el " + _fecha(co.limite(c, regla)) + "."}</span></form>') if corregible else ""
            cuerpo = (hero + paginas_caso._fallas("No se guardó.", errores) + f'<p class="mut">Versión {ultima["version"]}, entregada por {E(ultima["quien"] or "")} el {_fecha(ultima["entregada_local"])}.</p>'
                      f'<div class="card"><h3>Qué entendieron</h3><p>{_parrafo(ultima["contenido"]["resumen"])}</p></div><h2>Requisitos</h2>' + _requisitos(ultima["contenido"]) + _resto(ultima["contenido"])
                      + corregir + f'<details style="margin-top:14px"><summary>Ver la conversación</summary>{marco}</details>')
            return p.responder("Acta", cuerpo, activo, 400 if errores else 200)
        filas = contenido["requisitos"] + [{"tipo": "funcional", "texto": "", "sustento": ""}] * min(FILAS_LIBRES, co.MAX_REQUISITOS - len(contenido["requisitos"]))
        bloques = "".join(f"""<div class="card" style="margin-bottom:10px"><div><label for="t{n}">Requisito {n}</label><select id="t{n}" name="tipo">{"".join(
            f'<option value="{k}"{" selected" if k == x["tipo"] else ""}>{t}</option>' for k, t in co.TIPOS.items())}</select></div>
<div style="margin-top:8px"><label for="x{n}">Enunciado</label><textarea id="x{n}" name="texto" maxlength="1000" style="min-height:64px;font-family:inherit">{E(x["texto"])}</textarea></div>
<div style="margin-top:8px"><label for="s{n}">Qué dijo el cliente que lo respalda</label><textarea id="s{n}" name="sustento" maxlength="1000" style="min-height:48px;font-family:inherit">{E(x["sustento"])}</textarea></div></div>""" for n, x in enumerate(filas, 1))
        area = lambda k, rotulo, alto: f'<div><label for="{k}">{rotulo}</label><textarea id="{k}" name="{k}" maxlength="4000" style="min-height:{alto}px;font-family:inherit">{E(contenido[k])}</textarea></div>'
        aviso = '<div class="aviso" style="margin-bottom:14px">El plazo ya venció. Pueden entregarla, pero quedará marcada como tardía.</div>' if vencida and not (ultima and ultima["reabierta"]) else ""
        if ultima and ultima["version"] > 1:
            aviso += f'<div class="aviso" style="margin-bottom:14px">Están corrigiendo el acta (versión {ultima["version"]}). Mientras no la entreguen, vale la anterior.</div>'
        formulario = f"""<form method="post" class="f">{p.campo_csrf()}<input type="hidden" name="rev" value="{rev}">
{area("resumen", "Qué entendieron del problema, con sus palabras", 110)}
<div><b>Requisitos</b><p class="mut" style="font-size:13px">Uno por bloque. Un requisito no funcional debe poder medirse. Los bloques vacíos no se guardan; al guardar aparecen más.</p>{bloques}</div>
{area("contradicciones", "Contradicciones con lo que dijo otro cliente, si las hay", 70)}{area("pendientes", "Qué quedó por aclarar y con quién", 70)}
<div><button class="btn sec" name="accion" value="guardar">Guardar borrador</button> <button class="btn" name="accion" value="entregar">Entregar</button></div>
<p class="mut" style="font-size:13px">Plazo: {_fecha(co.limite(c, regla))}. La lee el profesor, y una IA la compara con la entrevista. No escriban datos personales reales.</p></form>"""
        cuerpo = hero + aviso + paginas_caso._fallas("Falta esto para entregar. Lo escrito quedó guardado como borrador." if guardado else "No se guardó.", errores)
        return p.responder("Acta", cuerpo + f'<div class="g2"><div>{formulario}</div><div><h3>La conversación</h3>{marco}</div></div>', activo, 400 if errores else 200)

    # ------------------------------------------------------------ el personal revisa
    def elegida(cid: int) -> tuple[dict, list[dict], dict | None]:
        c = (citas("WHERE c.id = %s", cid) or abort(404))[0]
        filas = [x for x in versiones(cid) if x["entregada"]]
        v = request.values.get("v", "")
        return c, filas, next((x for x in filas if str(x["version"]) == v), filas[0] if filas else None)

    @app.get("/simulador/citas/<int:cid>/acta")
    def acta_revision(cid):
        c, filas, a = elegida(cid)
        r, caso, regla = p.raiz(), paginas_caso.publicado(c["periodo"]), en.reglas(cfg())
        hero = _hero(f'<a href="{r}simulador">Entrevistas</a> · <a href="{r}simulador/{c["equipo_id"]}">{E(c["clase"])} {E(c["codigo"])}</a> · <a href="{r}entrevistas/{cid}">{E(_nombre_cliente(caso, c["cliente"]))}</a>', "Acta",
                     f'{_fecha(c["inicio"])} · {E(_nombre_modulo(caso, c["sistema"], c["modulo"]))} · {chip_acta(c, regla)}')
        if a is None:
            return p.responder("Acta", hero + '<div class="aviso">El equipo todavía no la ha entregado.</div>', "simulador")
        hechos = hechos_de(caso, c["sistema"]) if caso else []
        por_id, cotejo, requisitos = {h["id"]: h for h in hechos}, a["cotejo"] or [], a["contenido"]["requisitos"]
        base = f"{r}simulador/citas/{cid}/acta"
        bloques = []
        for n, x in enumerate(requisitos):
            m, k = co.medible(x), cotejo[n] if n < len(cotejo) else None
            partes = [f'<b>{n + 1}. {co.TIPOS[x["tipo"]]}</b> ' + ("" if m is None else f'<span class="chip {"ok" if m else "warn"}">{"tiene medida" if m else "sin medida"}</span>'),
                      f'<p>{_parrafo(x["texto"])}</p><p class="mut">Según el equipo, el cliente dijo: {_parrafo(x["sustento"])}</p>']
            if k:
                clase, texto = RESPALDOS[k["respaldo"]]
                partes.append("".join(f'<p><span class="chip {co.NIVELES[h["nivel"]][0]}">{E(h["id"])} · {co.NIVELES[h["nivel"]][1]}</span> {E(por_id[h["id"]]["referencia"]) if h["id"] in por_id else ""}</p>' for h in k["hechos"])
                              or '<p><span class="chip neu">no corresponde a ningún hecho del caso</span></p>')
                partes.append(f'<p><span class="chip {clase}">{texto}</span> {f"«{E(k["cita"])}»" if k["cita"] else ""}</p>')
                partes.append((f'<p>{E(k["nota"])}</p>' if k["nota"] else "") + ("" if k["por"] == "ia" else f'<p class="mut">Corregido por {E(k["por"])}.</p>'))
            if p.es_admin():
                actual = k or {"hechos": [], "respaldo": None}
                opciones = "".join(f'<option value="{v}"{" selected" if actual["respaldo"] is b else ""}>{t}</option>' for v, b, t in (("si", True, "Lo dijo el cliente"), ("no", False, "El cliente no lo dijo"), ("", None, "Por verificar")))
                partes.append(formulario_hechos(f"{base}/{n + 1}?v={a['version']}", actual["hechos"], f'<div><label for="r{n}">Respaldo</label><select id="r{n}" name="respaldo">{opciones}</select></div>'))
            bloques.append(f'<div class="card" id="q{n + 1}" style="margin-bottom:12px">{"".join(partes)}</div>')
        clase, texto = COTEJO[a["cotejo_estado"]]
        nf = [x for x in requisitos if x["tipo"] == "no_funcional"]
        niveles = list(co.mejor(cotejo).values())
        obtenidos = {x["hecho"] for x in p.q("SELECT hecho FROM sim.hechos_obtenidos WHERE cita_id = %s AND nivel = 'obtenido'", cid)}
        perdidos = sorted(obtenidos - set(co.mejor(cotejo)))
        botones = "" if not p.es_admin() else (
            f'<form method="post" action="{base}/comparar?v={a["version"]}" class="enlinea">{p.campo_csrf()}<button class="btn peq">{"Volver a comparar" if cotejo else "Comparar ahora"}</button></form> '
            + (f'<form method="post" action="{base}/reabrir" class="enlinea">{p.campo_csrf()}<button class="btn sec peq">Permitir que la corrijan</button></form>' if a is filas[0] and not a["reabierta"] else
               '<span class="mut">El equipo puede corregirla.</span>' if a["reabierta"] else ""))
        otras = " ".join(f'<a class="btn peq {"" if x is a else "sec"}" href="{base}?v={x["version"]}">Versión {x["version"]}</a>' for x in filas) if len(filas) > 1 else ""
        cuerpo = (hero + f'<p>{otras} <span class="mut">Entregada por {E(a["quien"] or "")} el {_fecha(a["entregada_local"])}{", tarde" if a["tarde"] else ""}.</span> <span class="chip {clase}">{texto}</span></p>'
                  + (_kpis([(str(niveles.count("completo")), "Hechos bien registrados"), (str(niveles.count("parcial") + niveles.count("contrario")), "Incompletos o mal entendidos"),
                            (str(sum(x["respaldo"] is False for x in cotejo)), "Requisitos sin respaldo"), (f"{sum(bool(co.medible(x)) for x in nf)} / {len(nf)}", "No funcionales con medida")]) if cotejo else "")
                  + f'<p style="margin:12px 0">{botones}</p>' + lista_hechos(hechos)
                  + f'<div class="card"><h3>Qué entendieron</h3><p>{_parrafo(a["contenido"]["resumen"])}</p></div><h2>Requisitos</h2>'
                  + ('<p class="mut">La comparación es una propuesta de la IA: lo que usted corrija se conserva aunque se vuelva a comparar.</p>' if cotejo else "") + "".join(bloques)
                  + ("<h2>Lo obtuvieron y no lo escribieron</h2>" + "".join(f'<p><span class="chip warn">{E(i)}</span> {E(por_id[i]["referencia"]) if i in por_id else ""}</p>' for i in perdidos) if cotejo and perdidos else "")
                  + "<h2>Lo demás</h2>" + _resto(a["contenido"]))
        return p.responder("Acta", cuerpo, "simulador")

    @app.post("/simulador/citas/<int:cid>/acta/comparar")
    def acta_comparar(cid):
        p.solo_admin()
        _, _, a = elegida(cid)
        if a is None:
            abort(404)
        if co.tomar(p._con(), a["id"]) is None:
            p.avisar("Ya se está comparando. Vuelva a cargar la página en un momento.", "bad")
        else:
            try:
                co.procesar(p._con(), a["id"])
                p.auditar("acta_comparada", f"cita {cid}, versión {a['version']}")
                p.avisar("Comparación lista.")
            except co.Fallo as e:
                p.avisar(f"No se pudo comparar: {E(str(e))}", "bad")
        return redirect(f"../acta?v={a['version']}")

    @app.post("/simulador/citas/<int:cid>/acta/<int:n>")
    def acta_corregir(cid, n):
        p.solo_admin()
        c, _, a = elegida(cid)
        if a is None or not 1 <= n <= len(a["contenido"]["requisitos"]):
            abort(404)
        hechos, error = leer_hechos({h["id"] for h in hechos_de(paginas_caso.publicado(c["periodo"]) or {"hechos": []}, c["sistema"])})
        if error:
            p.avisar(E(error), "bad")
        else:
            with p._con().transaction():
                k = p.q("SELECT cotejo FROM sim.actas WHERE id = %s FOR UPDATE", a["id"])[0]["cotejo"] or []
                k += [{"hechos": [], "respaldo": None, "cita": "", "nota": "", "por": "ia"} for _ in range(len(a["contenido"]["requisitos"]) - len(k))]
                respaldo = {"si": True, "no": False}.get(request.form.get("respaldo", ""))
                k[n - 1] = {**k[n - 1], "hechos": hechos, "respaldo": respaldo, "cita": k[n - 1]["cita"] if respaldo else "", "nota": "", "por": g.usuario["login"]}
                p.q("UPDATE sim.actas SET cotejo = %s::jsonb WHERE id = %s", json.dumps(k, ensure_ascii=False), a["id"])
            p._con().commit()
            p.auditar("acta_corregida", f"cita {cid}, versión {a['version']}, requisito {n}")
            p.avisar("Corrección guardada.")
        return redirect(f"../acta?v={a['version']}#q{n}")

    @app.post("/simulador/citas/<int:cid>/acta/reabrir")
    def acta_reabrir(cid):
        p.solo_admin()
        _, filas, _ = elegida(cid)
        if not filas:
            abort(404)
        # Si ya empezaron a corregirla, el permiso va en el borrador, que es lo que entregarán.
        p.ejecutar("UPDATE sim.actas SET reabierta = true WHERE id = (SELECT id FROM sim.actas WHERE cita_id = %s ORDER BY version DESC LIMIT 1)", cid)
        p.auditar("acta_reabierta", f"cita {cid}")
        p.avisar("El equipo puede corregir el acta y entregarla otra vez.")
        return redirect("../acta")
