"""Páginas del caso: cargar, editar, validar, versionar y publicar.

Las ven profesores y monitores; solo el administrador modifica. Contienen las soluciones: ninguna de estas
rutas puede entrar en PAGINAS_ESTUDIANTE.
"""
from __future__ import annotations

import json
from pathlib import Path

from flask import Response, abort, g, redirect, request

from . import caso as k, portal as p
from .sitio import E, _hero, _kpis, _tabla

EJEMPLO = Path("config/caso_ejemplo.yaml")
ESTADOS = {"borrador": ("warn", "borrador"), "publicado": ("ok", "publicado"), "archivado": ("neu", "archivado")}


def publicado(periodo: str) -> dict | None:
    """Contenido del caso que usan los equipos de un período."""
    filas = p.q("SELECT contenido FROM sim.casos WHERE periodo = %s AND estado = 'publicado'", periodo.removesuffix(k.PRACTICA))
    return filas[0]["contenido"] if filas else None


def _parrafos(texto: str) -> str:
    return "".join(f"<p>{E(x.strip()).replace(chr(10), '<br>')}</p>" for x in texto.split("\n\n") if x.strip())


def _seleccion(nombre: str, opciones, actual: str, rotulo: str) -> str:
    pares = opciones.items() if isinstance(opciones, dict) else opciones
    items = "".join(f'<option value="{E(v)}"{" selected" if v == actual else ""}>{E(t)}</option>' for v, t in pares)
    return f'<div><label for="c_{nombre}">{E(rotulo)}</label><select id="c_{nombre}" name="{nombre}">{items}</select></div>'


def _texto(nombre: str, valor: str, rotulo: str) -> str:
    return f'<div><label for="c_{nombre}">{E(rotulo)}</label><input id="c_{nombre}" type="text" name="{nombre}" value="{E(str(valor))}"></div>'


def _area(nombre: str, valor: str, rotulo: str, ayuda: str = "", alto: int = 90) -> str:
    return (f'<div><label for="c_{nombre}">{E(rotulo)}</label><textarea id="c_{nombre}" name="{nombre}" style="min-height:{alto}px;font-family:inherit">'
            f'{E(valor)}</textarea>{f"<div class=mut style=font-size:13px>{E(ayuda)}</div>" if ayuda else ""}</div>')


def _fallas(titulo: str, errores: list[str]) -> str:
    if not errores:
        return ""
    resto = f"<li>…y {len(errores) - 30} más</li>" if len(errores) > 30 else ""
    return f'<div class="flash bad">{E(titulo)}<ul class="lst">{"".join(f"<li>{E(x)}</li>" for x in errores[:30])}{resto}</ul></div>'


def registrar(app, cfg) -> None:
    def fila_o_404(cid: int) -> dict:
        filas = p.q("SELECT * FROM sim.casos WHERE id = %s", cid)
        if not filas:
            abort(404)
        return filas[0]

    def editable(f: dict) -> bool:
        return p.es_admin() and f["estado"] == "borrador" and f["periodo"] == str(cfg()["periodo"])

    def equipos_activos(periodo: str) -> int:
        return p.q("SELECT count(*) AS n FROM sim.equipos WHERE periodo = %s AND activo", periodo)[0]["n"]

    def crear(contenido: dict, nota: str) -> int:
        periodo = str(cfg()["periodo"])
        with p._con().transaction(), p._con().cursor() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(424246)")
            cur.execute("""INSERT INTO sim.casos (periodo, version, contenido, nota, creado_por)
                           SELECT %s, coalesce(max(version), 0) + 1, %s::jsonb, %s, %s FROM sim.casos WHERE periodo = %s RETURNING id, version""",
                        (periodo, _json(contenido), nota, g.usuario["login"], periodo))
            f = cur.fetchone()
        p._con().commit()
        p.auditar("caso_creado", f"{periodo} v{f['version']}: {nota}")
        return f["id"]

    def cambiar(cid: int, cambio, detalle: str) -> list[str]:
        """Aplica un cambio al borrador si el resultado se puede interpretar. Devuelve los errores."""
        p.solo_admin()
        if not editable(fila_o_404(cid)):
            abort(403)
        with p._con().transaction(), p._con().cursor() as cur:
            cur.execute("SELECT contenido FROM sim.casos WHERE id = %s AND estado = 'borrador' FOR UPDATE", (cid,))
            fila = cur.fetchone()
            if fila is None:
                abort(403)
            cambio(fila["contenido"])
            nuevo, errores = k.normalizar(fila["contenido"])
            if not errores:
                cur.execute("UPDATE sim.casos SET contenido = %s::jsonb, editado = now() WHERE id = %s", (_json(nuevo), cid))
        p._con().commit()
        if not errores:
            p.auditar("caso_editado", f"caso {cid}: {detalle}")
        return errores

    def buscar(lista: list[dict], ident: str) -> dict:
        return next((x for x in lista if x["id"] == ident), None) or abort(404)

    # ------------------------------------------------------------ lista y carga
    def lista(errores: list | None = None):
        r, periodo = p.raiz(), str(cfg()["periodo"])
        filas = []
        for f in p.q("""SELECT id, periodo, version, estado, nota, editado, creado_por, contenido->>'nombre' AS nombre,
                        jsonb_array_length(contenido->'hechos') AS n FROM sim.casos ORDER BY periodo DESC, version DESC"""):
            clase, texto = ESTADOS[f["estado"]]
            copiar = (f'<form method="post" action="{r}casos/{f["id"]}/copiar" class="enlinea">{p.campo_csrf()}<button class="btn peq sec">'
                      f'{"Nueva versión" if f["periodo"] == periodo else f"Usar en {E(periodo)}"}</button></form>') if p.es_admin() else ""
            filas.append([E(f["periodo"]), f'<a href="{r}casos/{f["id"]}"><b>{E(f["nombre"])}</b></a>', f'v{f["version"]}',
                          f'<span class="chip {clase}">{texto}</span>', str(f["n"]), E(f["nota"]), f'{f["editado"]:%d/%m/%Y %H:%M}', copiar])
        carga = f"""<h2>Cargar un caso</h2><div class="card"><form method="post" action="{r}casos" enctype="multipart/form-data" class="f">{p.campo_csrf()}
<div><label for="ar">Archivo YAML del caso</label><input id="ar" type="file" name="archivo" accept=".yaml,.yml" required></div>
<div><button class="btn">Cargar como borrador</button> <a class="btn sec" href="{r}casos/ejemplo">Descargar un ejemplo</a></div>
<div class="mut" style="font-size:13px">Entra al período {E(periodo)} como borrador nuevo: no reemplaza nada y los estudiantes no lo ven.</div></form></div>""" if p.es_admin() else ""
        cuerpo = (_hero("Simulador de clientes", "Caso", "Los clientes, los sistemas y los hechos que cada equipo debe descubrir. Contiene las soluciones: los estudiantes no tienen acceso.")
                  + _fallas("El archivo no se cargó.", errores or [])
                  + (_tabla(["Período", "Caso", "Versión", "Estado", "Hechos", "Origen", "Última edición", ""], filas, {4}) if filas
                     else '<div class="aviso">Todavía no hay ningún caso cargado.</div>') + carga)
        return p.responder("Caso", cuerpo, "casos", 400 if errores else 200)

    @app.get("/casos")
    def casos():
        return lista()

    @app.post("/casos")
    def caso_cargar():
        p.solo_admin()
        archivo = request.files.get("archivo")
        try:
            texto = archivo.read().decode("utf-8-sig") if archivo else ""
        except UnicodeDecodeError:
            return lista(["El archivo debe estar guardado en UTF-8."])
        contenido, errores = k.leer(texto)
        if errores:
            return lista(errores)
        cid = crear(contenido, f"archivo {archivo.filename or ''}"[:120])
        p.avisar("Caso cargado como borrador.")
        return redirect(f"casos/{cid}")

    @app.get("/casos/ejemplo")
    def caso_ejemplo():
        return Response(EJEMPLO.read_text(encoding="utf-8"), mimetype="application/yaml",
                        headers={"Content-Disposition": 'attachment; filename="caso_ejemplo.yaml"'})

    @app.get("/casos/<int:cid>/descargar")
    def caso_descargar(cid):
        f = fila_o_404(cid)
        return Response(k.escribir(f["contenido"]), mimetype="application/yaml",
                        headers={"Content-Disposition": f'attachment; filename="caso_{"".join(x for x in f["periodo"] if x.isalnum())}_v{f["version"]}.yaml"'})

    @app.post("/casos/<int:cid>/copiar")
    def caso_copiar(cid):
        p.solo_admin()
        f = fila_o_404(cid)
        nuevo = crear(f["contenido"], f"copia de {f['periodo']} v{f['version']}")
        p.avisar("Borrador creado. El caso de origen no cambia.")
        return redirect(f"../{nuevo}")

    # ------------------------------------------------------------ un caso
    @app.get("/casos/<int:cid>")
    def caso(cid):
        f, r = fila_o_404(cid), p.raiz()
        c, edita, base = f["contenido"], editable(f), f"{r}casos/{cid}"
        faltas = k.validar(c, equipos_activos(f["periodo"]))
        clase, texto = ESTADOS[f["estado"]]
        sistemas = []
        for s in c["sistemas"]:
            hs, n = k.hechos_de(c, s["id"]), sum(x["donde"] == s["id"] for x in faltas)
            sistemas.append([f'<a href="{base}/sistemas/{E(s["id"])}"><b>{E(s["id"])} · {E(s["nombre"])}</b></a>',
                             f'{sum(m["tipo"] == "fijo" for m in s["modulos"])} fijos de {len(s["modulos"])}', str(len(hs)),
                             str(sum(h["importancia"] == "esencial" for h in hs)), str(sum(h["tipo"] == "no_funcional" for h in hs)),
                             f'<span class="chip warn">{n} por resolver</span>' if n else '<span class="chip ok">completo</span>'])
        clientes = [[f'<a href="{base}/clientes/{E(x["id"])}"><b>{E(x["nombre"])}</b></a>', E(x["cargo"]),
                     E("; ".join(f'{h["dia"]} {h["desde"]}–{h["hasta"]}' for h in x["horario"]) or "sin horario"), f'{x["duracion"]} min',
                     str(k.citas_por_semana(x)), str(sum(x["id"] in h["clientes"] for h in c["hechos"]))] for x in c["clientes"]]
        pendientes = "".join(f'<li>{f"<b>{E(x["donde"])}</b> · " if x["donde"] else ""}{E(x["texto"])}'
                             + (f' <span class="mut">{", ".join(f"""<a href="{base}/hechos/{E(h)}">{E(h)}</a>""" for h in x["hechos"][:6])}{"…" if len(x["hechos"]) > 6 else ""}</span>' if x["hechos"] else "")
                             + "</li>" for x in faltas)
        if f["estado"] != "borrador":
            revision = ""
        elif faltas:
            revision = f'<h2>Falta para publicar</h2><div class="card"><ul class="lst">{pendientes}</ul></div>'
        elif edita:
            revision = f"""<h2>Publicar</h2><div class="card"><form method="post" action="{base}/publicar" class="f">{p.campo_csrf()}
<label><input type="checkbox" name="confirmar" value="1" required> Revisé el contenido. Al publicarlo ya no se edita y reemplaza al que esté publicado en este período</label>
<div><button class="btn">Publicar el caso</button></div></form></div>"""
        else:
            revision = '<div class="aviso">El caso pasa todas las comprobaciones y está listo para publicar.</div>'
        generales = f"""<h2>Datos generales</h2><div class="card"><form method="post" action="{base}/general" class="f">{p.campo_csrf()}
{_texto("nombre", c["nombre"], "Nombre del caso")}{_area("presentacion", c["presentacion"], "Presentación para los estudiantes", "Es lo único de esta página que verán los estudiantes, cuando el caso esté publicado.", 160)}
<div><button class="btn">Guardar</button></div></form></div>""" if edita else f'<h2>Presentación para los estudiantes</h2><div class="card">{_parrafos(c["presentacion"]) or "Sin texto."}</div>'
        borrar = (f'<form method="post" action="{base}/eliminar" style="margin-top:12px">{p.campo_csrf()}<label><input type="checkbox" name="confirmar" value="1" required> '
                  'Eliminar este borrador de forma permanente</label> <button class="btn peligro peq">Eliminar</button></form>') if edita else ""
        cuerpo = (_hero(f'<a href="{r}casos">Caso</a> · período {E(f["periodo"])} · versión {f["version"]}', E(c["nombre"]),
                        f'<span class="chip {clase}">{texto}</span>' + (f' desde el {f["publicado"]:%d/%m/%Y}' if f["publicado"] else ""),
                        f'<a class="btn sec" href="{base}/descargar">Descargar YAML</a>')
                  + revision + "<h2>Sistemas</h2>" + _tabla(["Sistema", "Módulos", "Hechos", "Esenciales", "No funcionales", "Revisión"], sistemas, {2, 3, 4})
                  + "<h2>Clientes</h2>" + _tabla(["Cliente", "Cargo", "Horario", "Cita", "Citas por semana", "Hechos que conoce"], clientes, {4, 5}) + generales + borrar)
        return p.responder(c["nombre"], cuerpo, "casos")

    def tras_cambio(errores: list[str], destino: str, bien: str):
        if errores:
            p.avisar("No se guardó. " + "; ".join(E(x) for x in errores[:5]) + ".", "bad")
        else:
            p.avisar(bien)
        return redirect(p.raiz() + destino)

    @app.post("/casos/<int:cid>/general")
    def caso_general(cid):
        datos = {x: request.form.get(x, "") for x in ("nombre", "presentacion")}
        return tras_cambio(cambiar(cid, lambda c: c.update(datos), "datos generales"), f"casos/{cid}", "Datos generales guardados.")

    @app.post("/casos/<int:cid>/eliminar")
    def caso_eliminar(cid):
        p.solo_admin()
        f = fila_o_404(cid)
        if not editable(f):
            abort(403)
        if request.form.get("confirmar") == "1" and p.ejecutar("DELETE FROM sim.casos WHERE id = %s AND estado = 'borrador' RETURNING id", cid):
            p.auditar("caso_eliminado", f"{f['periodo']} v{f['version']}")
            p.avisar("Borrador eliminado.")
            return redirect("../../casos")
        return redirect(f"../{cid}")

    @app.post("/casos/<int:cid>/publicar")
    def caso_publicar(cid):
        p.solo_admin()
        f = fila_o_404(cid)
        if not editable(f):
            abort(403)
        con = p._con()
        error = ""
        with con.transaction(), con.cursor() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(424246)")
            cur.execute("SELECT contenido FROM sim.casos WHERE id = %s AND estado = 'borrador' FOR UPDATE", (cid,))
            fila = cur.fetchone()
            contenido = fila["contenido"] if fila else abort(403)
            cur.execute("SELECT clase, codigo, sistema FROM sim.equipos WHERE periodo = %s AND activo", (f["periodo"],))
            grupos = cur.fetchall()
            ids = {s["id"] for s in contenido["sistemas"]}
            cur.execute("SELECT 1 FROM sim.casos WHERE periodo = %s AND estado = 'publicado'", (f["periodo"],))
            # Antes del primer caso, «sistema» puede ser un texto libre; después es siempre un sistema del caso.
            sueltos = [f"{x['clase']} {x['codigo']}" for x in grupos if x["sistema"] and x["sistema"] not in ids] if cur.fetchone() else []
            if request.form.get("confirmar") != "1":
                error = "Marque la casilla de confirmación."
            elif k.validar(contenido, len(grupos)):
                error = "El caso todavía tiene puntos por resolver."
            elif sueltos:
                error = f"Estos grupos tienen un sistema que ya no existe en el caso: {', '.join(sueltos)}."
            else:
                cur.execute("UPDATE sim.casos SET estado = 'archivado' WHERE periodo = %s AND estado = 'publicado'", (f["periodo"],))
                cur.execute("UPDATE sim.casos SET estado = 'publicado', publicado = now() WHERE id = %s", (cid,))
        con.commit()
        if error:
            p.avisar(E(error), "bad")
        else:
            p.auditar("caso_publicado", f"{f['periodo']} v{f['version']}")
            p.avisar(f'Caso publicado. Ahora asigne un sistema a cada equipo en <a href="{p.raiz()}grupos">Grupos</a>.')
        return redirect(f"../{cid}")

    # ------------------------------------------------------------ clientes
    @app.route("/casos/<int:cid>/clientes/<ident>", methods=["GET", "POST"])
    def caso_cliente(cid, ident):
        f, r = fila_o_404(cid), p.raiz()
        x = buscar(f["contenido"]["clientes"], ident)
        errores = []
        if request.method == "POST":
            nuevo = {c: request.form.get(c, "") for c in ("nombre", "cargo", "saludo", "personalidad", "limites", "duracion")}
            nuevo["horario"] = []
            for linea in filter(str.strip, request.form.get("horario", "").splitlines()):
                partes = linea.replace("-", " ").replace("–", " ").split()
                nuevo["horario"].append(dict(zip(("dia", "desde", "hasta"), partes)) if len(partes) == 3 else {"dia": linea.strip()[:40]})
            errores = cambiar(cid, lambda c: buscar(c["clientes"], ident).update(nuevo), f"cliente {ident}")
            if not errores:
                p.avisar("Cliente guardado.")
                return redirect(f"../../{cid}")
            x = {**x, **nuevo}
        horario = request.form.get("horario") if errores else "\n".join(f'{h["dia"]} {h["desde"]} {h["hasta"]}' for h in x["horario"])
        if editable(f):
            cuerpo = f"""<div class="card"><form method="post" action="" class="f">{p.campo_csrf()}<div class="campos">{_texto("nombre", x["nombre"], "Nombre")}
{_texto("cargo", x["cargo"], "Cargo")}{_texto("duracion", x["duracion"], "Duración de la cita (minutos)")}</div>
{_area("horario", horario, "Horario de atención", "Una franja por línea: día, inicio y fin. Ejemplo: martes 14:00 17:00")}
{_area("saludo", x.get("saludo", ""), "Cómo recibe al equipo", "Va después de «Buenos días». Debe decir quién es y preguntar con quién habla. Vacío: un saludo general con su nombre y cargo.")}
{_area("personalidad", x["personalidad"], "Personalidad y forma de hablar", alto=130)}{_area("limites", x["limites"], "Qué puede y qué no puede decidir", alto=130)}
<div><button class="btn">Guardar cliente</button></div></form></div>"""
        else:
            cuerpo = (f'<div class="card"><p><b>Horario:</b> {E(horario) or "sin horario"} · citas de {x["duracion"]} min</p>{f"<h3>Cómo recibe al equipo</h3>{_parrafos(x["saludo"])}" if x.get("saludo") else ""}<h3>Personalidad</h3>{_parrafos(x["personalidad"])}'
                      f'<h3>Qué puede decidir</h3>{_parrafos(x["limites"])}</div>')
        hero = _hero(f'<a href="{r}casos/{cid}">{E(f["contenido"]["nombre"])}</a> · cliente {E(ident)}', E(x["nombre"]), E(x["cargo"]))
        return p.responder(x["nombre"], hero + _fallas("No se guardó.", errores) + cuerpo, "casos", 400 if errores else 200)

    # ------------------------------------------------------------ sistemas
    @app.get("/casos/<int:cid>/sistemas/<ident>")
    def caso_sistema(cid, ident):
        f, r = fila_o_404(cid), p.raiz()
        c, edita, base = f["contenido"], editable(f), f"{r}casos/{cid}"
        s, hechos = buscar(c["sistemas"], ident), k.hechos_de(c, ident)
        nombres = {x["id"]: x["nombre"] for x in c["clientes"]}
        bloques = []
        for m in s["modulos"] + [{"id": "", "nombre": "Todo el sistema", "tipo": "", "vistas": {}}]:
            suyos = [h for h in hechos if h["modulo"] == m["id"]]
            if not m["id"] and not suyos:
                continue
            filas = [[f'<a href="{base}/hechos/{E(h["id"])}">{E(h["id"])}</a>',
                      E(k.TIPOS[h["tipo"]]) + (f'<br><span class="mut">{E(k.CALIDADES[h["calidad"]])}</span>' if h["calidad"] else ""),
                      E(", ".join(nombres[x] for x in h["clientes"])), E(h["referencia"] or "—"),
                      '<span class="chip ok">completo</span>' if h["se_revela_si"] and h["lo_que_dice"] and h["referencia"] and (h["respuesta_vaga"] or h["importancia"] != "esencial") else '<span class="chip warn">incompleto</span>'] for h in suyos]
            vistas = "".join(f"<li><b>{E(nombres[i])}:</b> {E(v)}</li>" if v else f"<li><b>{E(nombres[i])}:</b> sin acceso</li>" for i, v in m["vistas"].items())
            chip = f'<span class="chip {"ok" if m["tipo"] == "fijo" else "neu"}">{m["tipo"]}</span>' if m["tipo"] else ""
            bloques.append(f'<h2>{E(m["id"])} {E(m["nombre"])} {chip}</h2>' + _tabla(["Hecho", "Tipo", "Quién lo sabe", "Requisito de referencia", ""], filas)
                           + (f'<details><summary>Qué hace cada cliente en este módulo</summary><ul class="lst">{vistas}</ul></details>' if vistas else ""))
        escenas = "".join(f'<h3>{E(nombres[i])}</h3><p><b>Abre con:</b> {E(x["apertura"] or "—")}</p>{_parrafos(x["situacion"])}' for i, x in s["por_cliente"].items())
        formulario = f"""<h2>Datos del sistema</h2><div class="card"><form method="post" action="{base}/sistemas/{E(ident)}" class="f">{p.campo_csrf()}
{_texto("nombre", s["nombre"], "Nombre")}{_area("descripcion", s["descripcion"], "Descripción para el equipo", "La ven los estudiantes que tengan este sistema.")}
{_area("prioridades", s["prioridades"], "Prioridades del Product Owner", "No la ven los estudiantes.")}
<h3>Módulos</h3><div class="campos">{"".join(_seleccion(f"tipo_{m['id']}", (("fijo", "Fijo"), ("electivo", "Electivo")), m["tipo"], f"{m['id']} {m['nombre']}") for m in s["modulos"])}</div>
<div><button class="btn">Guardar sistema</button></div></form><p class="mut">Para agregar módulos o cambiar lo que cada cliente sabe del sistema, descargue el YAML, edítelo y cárguelo como versión nueva.</p></div>""" if edita else ""
        cuerpo = (_hero(f'<a href="{base}">{E(c["nombre"])}</a> · sistema {E(ident)}', E(s["nombre"]), E(s["descripcion"]),
                        f'<a class="btn" href="{base}/hechos/nuevo?sistema={E(ident)}">Agregar un hecho</a>' if edita else "")
                  + _kpis([(str(len(hechos)), "Hechos"), (str(sum(h["importancia"] == "esencial" for h in hechos)), "Esenciales"),
                           (str(sum(h["tipo"] == "no_funcional" for h in hechos)), "No funcionales"), (str(sum(bool(h["contradice"]) for h in hechos)), "Contradicciones")])
                  + "".join(bloques) + (f'<h2>Punto de partida de cada cliente</h2><div class="card">{escenas}</div>' if escenas else "") + formulario)
        return p.responder(s["nombre"], cuerpo, "casos")

    @app.post("/casos/<int:cid>/sistemas/<ident>")
    def caso_sistema_guardar(cid, ident):
        def cambio(c):
            s = buscar(c["sistemas"], ident)
            s.update({x: request.form.get(x, "") for x in ("nombre", "descripcion", "prioridades")})
            for m in s["modulos"]:
                m["tipo"] = request.form.get(f"tipo_{m['id']}", m["tipo"])
        return tras_cambio(cambiar(cid, cambio, f"sistema {ident}"), f"casos/{cid}/sistemas/{ident}", "Sistema guardado.")

    # ------------------------------------------------------------ hechos
    @app.route("/casos/<int:cid>/hechos/<ident>", methods=["GET", "POST"])
    def caso_hecho(cid, ident):
        f, r = fila_o_404(cid), p.raiz()
        c, nuevo, errores = f["contenido"], ident == "nuevo", []
        if nuevo:
            sid = request.values.get("sistema", "")
            h = {"id": "", "sistema": sid, "modulo": "", "clientes": [], "tipo": "regla", "calidad": "", "se_revela_si": "", "respuesta_vaga": "", "lo_que_dice": "",
                 "referencia": "", "importancia": "esencial", "contradice": ""}
            if not editable(f):
                abort(403)
        else:
            h = buscar(c["hechos"], ident)
        s = buscar(c["sistemas"], h["sistema"])
        if request.method == "POST":
            h = {**h, **{x: request.form.get(x, "").strip() for x in ("id", "modulo", "tipo", "calidad", "se_revela_si", "respuesta_vaga", "lo_que_dice", "referencia", "importancia", "contradice")},
                 "clientes": request.form.getlist("clientes")}
            if h["tipo"] != "no_funcional":
                h["calidad"] = ""

            def cambio(contenido):
                if nuevo:
                    contenido["hechos"].append(h)
                else:
                    buscar(contenido["hechos"], ident).update(h)
            errores = ["El identificador «nuevo» está reservado."] if h["id"] == "nuevo" else cambiar(cid, cambio, f"hecho {h['id']}")
            if not errores:
                p.avisar(f"Hecho {E(h['id'])} guardado.")
                return redirect(f"../sistemas/{s['id']}")
        otros = [("", "—")] + [(x["id"], f'{x["id"]} · {x["referencia"][:70]}') for x in k.hechos_de(c, s["id"]) if x["id"] != ident]
        if editable(f):
            marcas = "".join(f'<label style="font-weight:400"><input type="checkbox" name="clientes" value="{E(x["id"])}"{" checked" if x["id"] in h["clientes"] else ""}> {E(x["nombre"])}</label>'
                             for x in c["clientes"])
            cuerpo = f"""<div class="card"><form method="post" action="" class="f">{p.campo_csrf()}<input type="hidden" name="sistema" value="{E(s["id"])}"><div class="campos">
{_texto("id", h["id"], "Identificador")}{_seleccion("modulo", [("", "Todo el sistema (solo no funcionales)")] + [(m["id"], f"{m['id']} {m['nombre']} ({m['tipo']})") for m in s["modulos"]], h["modulo"], "Módulo")}
{_seleccion("tipo", k.TIPOS, h["tipo"], "Tipo")}{_seleccion("calidad", {"": "No aplica", **k.CALIDADES}, h["calidad"], "Característica de calidad")}
{_seleccion("importancia", (("esencial", "Esencial"), ("deseable", "Deseable")), h["importancia"], "Importancia")}</div>
<div><label>Quién lo sabe</label>{marcas}</div>
{_area("se_revela_si", h["se_revela_si"], "Se descubre si preguntan…", "Describa el tema de la pregunta, no una frase exacta.")}
{_area("respuesta_vaga", h["respuesta_vaga"], "Primera respuesta, vaga", "Lo que contesta a una pregunta general: ambiguo o incompleto, pero no falso. Obligatoria en los esenciales.")}
{_area("lo_que_dice", h["lo_que_dice"], "Lo que dice si precisan la pregunta", "En sus palabras, como una molestia o un ejemplo. Sin la solución.")}
{_area("referencia", h["referencia"], "Requisito de referencia", "Lo que el equipo debería concluir. Si es no funcional, con una medida. Nunca llega al cliente simulado ni a los estudiantes.")}
{_seleccion("contradice", otros, h["contradice"], "Contradice a")}
<div><button class="btn">Guardar hecho</button></div></form></div>"""
            if not nuevo:
                cuerpo += f'<form method="post" action="{r}casos/{cid}/hechos/{E(ident)}/eliminar" style="margin-top:12px">{p.campo_csrf()}<button class="btn peligro peq">Eliminar este hecho</button></form>'
        else:
            nombres = {x["id"]: x["nombre"] for x in c["clientes"]}
            cuerpo = _tabla(["Campo", "Contenido"], [[a, E(b or "—")] for a, b in (
                ("Módulo", h["modulo"]), ("Tipo", k.TIPOS[h["tipo"]]), ("Calidad", k.CALIDADES.get(h["calidad"], "")), ("Importancia", h["importancia"]),
                ("Quién lo sabe", ", ".join(nombres[x] for x in h["clientes"])), ("Se descubre si preguntan", h["se_revela_si"]), ("Primera respuesta, vaga", h["respuesta_vaga"]),
                ("Lo que dice si precisan la pregunta", h["lo_que_dice"]),
                ("Requisito de referencia", h["referencia"]), ("Contradice a", h["contradice"]))])
        titulo = "Hecho nuevo" if nuevo else ident
        hero = _hero(f'<a href="{r}casos/{cid}/sistemas/{E(s["id"])}">{E(s["id"])} · {E(s["nombre"])}</a>', E(titulo))
        return p.responder(titulo, hero + _fallas("No se guardó.", errores) + cuerpo, "casos", 400 if errores else 200)

    @app.post("/casos/<int:cid>/hechos/<ident>/eliminar")
    def caso_hecho_eliminar(cid, ident):
        sid = next((h["sistema"] for h in fila_o_404(cid)["contenido"]["hechos"] if h["id"] == ident), None) or abort(404)
        errores = cambiar(cid, lambda c: c["hechos"].remove(buscar(c["hechos"], ident)), f"hecho {ident} eliminado")
        return tras_cambio(errores, f"casos/{cid}/sistemas/{sid}", f"Hecho {E(ident)} eliminado.")


def _json(dato) -> str:
    return json.dumps(dato, ensure_ascii=False)
