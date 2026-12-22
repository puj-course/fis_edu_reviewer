"""Períodos y grupos del curso: registro de equipos, integrantes y cuentas de estudiantes.

- El profesor crea los grupos de una clase de una sola vez y pega la lista de integrantes; el portal
  crea las cuentas y muestra las contraseñas una sola vez.
- Cada estudiante ve únicamente «Mi equipo»; el equipo sale de su cuenta, nunca de la dirección.
- Abrir un período nuevo archiva la configuración y las rúbricas del anterior, que se puede seguir consultando.
"""
from __future__ import annotations

import copy
import datetime as dt
import re

from flask import abort, g, redirect, request, session

from . import configuracion, paginas_caso, portal as p
from .caso import nombre_sistema
from .sitio import E, _hero, _tabla

ROLES = ("Desarrollador", "Scrum Master", "QA Lead")
MAX_LINEAS = 40


def leer_integrantes(texto: str) -> tuple[list[dict], list[str]]:
    """Una línea por estudiante: usuario; nombre; usuario de GitHub; rol. Los dos últimos son opcionales."""
    filas, errores, usuarios, cuentas = [], [], set(), set()
    lineas = [(n, x.strip()) for n, x in enumerate(texto.splitlines(), 1) if x.strip()]
    if not lineas:
        return [], ["No hay integrantes en la lista."]
    if len(lineas) > MAX_LINEAS:
        return [], [f"Máximo {MAX_LINEAS} integrantes por vez."]
    for n, linea in lineas:
        sep = next((s for s in (";", "\t") if s in linea), ",")
        partes = [x.strip() for x in linea.split(sep)] + ["", "", ""]
        login, nombre, github = partes[0].lower(), partes[1], partes[2].lstrip("@")
        rol = next((r for r in ROLES if r.lower() == partes[3].lower()), None) if partes[3] else ROLES[0]
        if not re.fullmatch(r"[a-z0-9._@-]{3,64}", login):
            errores.append(f"Línea {n}: usuario inválido «{partes[0]}».")
        if not nombre or len(nombre) > 120:
            errores.append(f"Línea {n}: falta el nombre o es demasiado largo.")
        if github and not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})", github):
            errores.append(f"Línea {n}: usuario de GitHub inválido «{github}».")
        if rol is None:
            errores.append(f"Línea {n}: el rol debe ser {', '.join(ROLES)}.")
        if login in usuarios or (github and github.lower() in cuentas):
            errores.append(f"Línea {n}: usuario o cuenta de GitHub repetidos en la lista.")
        usuarios.add(login)
        cuentas.add(github.lower())
        filas.append({"login": login, "nombre": nombre, "github": github or None, "rol": rol})
    return filas, errores


def guardar_integrantes(con, equipo: dict, filas: list[dict]) -> tuple[list[tuple[str, str, str]], list[str]]:
    """Agrega o actualiza integrantes, todo o nada. Devuelve las claves nuevas (usuario, nombre, clave) y los errores."""
    errores, nuevas = [], []
    with con.transaction(), con.cursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(424245)")
        for f in filas:
            cur.execute("SELECT rol, activo FROM portal.usuarios WHERE login = %s", (f["login"],))
            f["cuenta"] = cur.fetchone()
            if f["cuenta"] and f["cuenta"]["rol"] != "estudiante":
                errores.append(f"{f['login']} ya es una cuenta de profesor o monitor.")
            cur.execute("""SELECT i.login, e.clase, e.codigo FROM sim.integrantes i JOIN sim.equipos e ON e.id = i.equipo_id
                           WHERE i.periodo = %s AND ((i.login = %s AND i.equipo_id <> %s) OR (lower(i.github) = lower(%s) AND i.login <> %s))""",
                        (equipo["periodo"], f["login"], equipo["id"], f["github"], f["login"]))
            for x in cur.fetchall():
                motivo = "ya está en" if x["login"] == f["login"] else f"usa la misma cuenta de GitHub que {x['login']}, de"
                errores.append(f"{f['login']} {motivo} {x['clase']} {x['codigo']}.")
        if errores:
            return [], errores
        for f in filas:
            if f["cuenta"] is None or not f["cuenta"]["activo"]:
                clave = p.generar_clave()
                cur.execute("""INSERT INTO portal.usuarios (login, nombre, clave, rol) VALUES (%s, %s, %s, 'estudiante')
                               ON CONFLICT (login) DO UPDATE SET nombre = EXCLUDED.nombre, clave = EXCLUDED.clave, activo = true,
                               version = portal.usuarios.version + 1""", (f["login"], f["nombre"], p.hash_clave(clave)))
                nuevas.append((f["login"], f["nombre"], clave))
            else:
                cur.execute("UPDATE portal.usuarios SET nombre = %s WHERE login = %s", (f["nombre"], f["login"]))
            cur.execute("""INSERT INTO sim.integrantes (equipo_id, periodo, login, github, rol) VALUES (%s, %s, %s, %s, %s)
                           ON CONFLICT (periodo, login) DO UPDATE SET github = EXCLUDED.github, rol = EXCLUDED.rol""",
                        (equipo["id"], equipo["periodo"], f["login"], f["github"], f["rol"]))
    return nuevas, []


def registrar(app, cfg, cfg_vista) -> None:
    def equipo_o_404(eid: int, editar: bool = False) -> dict:
        filas = p.q("SELECT * FROM sim.equipos WHERE id = %s", eid)
        if not filas:
            abort(404)
        if editar:
            p.solo_admin()
            if filas[0]["periodo"] != str(cfg()["periodo"]):
                abort(403)  # los períodos cerrados son solo de consulta
        return filas[0]

    def chip_repo(e: dict, c: dict, repos: dict, error: str | None) -> str:
        if not e["repo"].startswith(f'{c["org"]}/{c["repo_prefijo"]}'):
            return '<span class="chip warn">fuera del prefijo: no se revisa</span>'
        if error:
            return '<span class="chip neu">sin conexión con GitHub</span>'
        x = repos.get(e["repo"].lower())
        if x is None:
            return '<span class="chip warn">aún no existe en GitHub</span>'
        return '<span class="chip neu">excluido</span>' if x["excluido"] else '<span class="chip ok">listo</span>'

    @app.get("/grupos")
    def grupos():
        c, r = cfg_vista(), p.raiz()
        periodo, visto = str(c["periodo"]), g.get("periodo_visto")
        editar = p.es_admin() and not visto
        lista = p.q("""SELECT e.*, count(i.login) AS n FROM sim.equipos e LEFT JOIN sim.integrantes i ON i.equipo_id = e.id
                       WHERE e.periodo = %s GROUP BY e.id ORDER BY e.clase, length(e.codigo), e.codigo""", periodo)
        caso = paginas_caso.publicado(periodo)
        repos, error = ([], None) if visto else p.repos_del_periodo(c)
        por_repo = {x["repo"].lower(): x for x in repos}
        filas = [[f'<a href="{r}grupos/{e["id"]}"><b>{E(e["clase"])} · {E(e["codigo"])}</b></a>', E(e["nombre"] or "—"), E(nombre_sistema(caso, e["sistema"]) or "sin asignar"),
                  str(e["n"]), f'<a href="https://github.com/{E(e["repo"])}"><code>{E(e["repo"].split("/")[-1])}</code></a>',
                  "—" if visto else chip_repo(e, c, por_repo, error),
                  '<span class="chip ok">activo</span>' if e["activo"] else '<span class="chip neu">inactivo</span>'] for e in lista]
        registrados = {e["repo"].lower() for e in lista}
        sueltos = [x["equipo"] for x in repos if x["repo"].lower() not in registrados and not x["excluido"]]
        nuevo = f"""<h2>Crear grupos</h2><div class="card"><form method="post" action="{r}grupos" class="f">{p.campo_csrf()}<div class="campos">
<div><label for="cl">Número de clase</label><input id="cl" type="text" name="clase" required pattern="[A-Za-z0-9-]{{1,12}}" placeholder="1204"></div>
<div><label for="ca">Cuántos grupos</label><input id="ca" type="number" name="cantidad" min="1" max="12" value="4" required></div></div>
<div><button class="btn">Crear grupos</button> <span class="mut" style="font-size:13px">Se registran como G1, G2… con el repo
<code>{E(c["repo_prefijo"])}&lt;clase&gt;_G1</code>. No se crea nada en GitHub y los grupos que ya existan no cambian.</span></div></form></div>""" if editar else ""
        periodos = "".join(f'<button class="btn peq sec" name="periodo" value="{E(x)}">{E(x)}</button> ' for x in configuracion.periodos_anteriores(p._con()) if x != visto)
        otros = (f'<h2>Períodos anteriores</h2><form method="post" action="{r}periodos/ver">{p.campo_csrf()}{periodos}</form>' if periodos else "")
        cuerpo = (_hero(f"Período {E(periodo)}", "Grupos", "Equipos del curso, sus integrantes y el repositorio de cada uno.",
                        f'<a class="btn sec" href="{r}periodos/nuevo">Abrir un período nuevo</a>' if editar else "")
                  + (_tabla(["Grupo", "Nombre", "Sistema", "Integrantes", "Repositorio", "GitHub", "Estado"], filas, {3}) if filas
                     else '<div class="aviso">Todavía no hay grupos registrados en este período.</div>')
                  + (f'<p class="mut">Repos del período sin grupo registrado: {E(", ".join(sueltos))}. Se revisan, pero sus estudiantes no tienen acceso.</p>' if sueltos else "")
                  + nuevo + otros)
        return p.responder("Grupos", cuerpo, "grupos")

    @app.post("/grupos")
    def grupos_crear():
        p.solo_admin()
        c = cfg()
        clase, cantidad = request.form.get("clase", "").strip(), request.form.get("cantidad", "")
        if not re.fullmatch(r"[A-Za-z0-9-]{1,12}", clase) or not cantidad.isdecimal() or not 1 <= int(cantidad) <= 12:
            p.avisar("Indique el número de clase y entre 1 y 12 grupos.", "bad")
            return redirect("grupos")
        creados = []
        for i in range(1, int(cantidad) + 1):
            creados += p.ejecutar("""INSERT INTO sim.equipos (periodo, clase, codigo, repo) VALUES (%s, %s, %s, %s)
                                     ON CONFLICT DO NOTHING RETURNING codigo""",
                                  str(c["periodo"]), clase, f"G{i}", f'{c["org"]}/{c["repo_prefijo"]}{clase}_G{i}')
        p.auditar("grupos_creados", f"{c['periodo']} {clase}: {', '.join(x['codigo'] for x in creados) or 'ninguno'}")
        p.avisar(f"Grupos creados: {len(creados)}." + (" Los demás ya existían." if len(creados) < int(cantidad) else ""))
        return redirect("grupos")

    def ficha(e: dict, claves: list | None = None, errores: list | None = None, texto: str = ""):
        r, c = p.raiz(), cfg()
        editar = p.es_admin() and e["periodo"] == str(c["periodo"])
        base = f'{r}grupos/{e["id"]}'
        caso = paginas_caso.publicado(e["periodo"])
        if caso:
            sistemas = [("", "Sin asignar")] + [(s["id"], f'{s["id"]} · {s["nombre"]}') for s in caso["sistemas"]]
            if e["sistema"] not in dict(sistemas):
                sistemas.append((e["sistema"], e["sistema"]))
            campo_sistema = '<select id="si" name="sistema">' + "".join(
                f'<option value="{E(v)}"{" selected" if v == e["sistema"] else ""}>{E(t)}</option>' for v, t in sistemas) + "</select>"
        else:
            campo_sistema = f'<input id="si" type="text" name="sistema" maxlength="120" value="{E(e["sistema"])}">'
        filas = []
        for x in p.q("""SELECT i.login, i.github, i.rol, u.nombre, u.activo, u.ultimo_ingreso FROM sim.integrantes i
                        JOIN portal.usuarios u USING (login) WHERE i.equipo_id = %s ORDER BY u.nombre""", e["id"]):
            volver = f'<input type="hidden" name="volver" value="grupos/{e["id"]}">'
            acciones = (f'<form method="post" action="{r}admin/usuarios/{E(x["login"])}/clave" class="enlinea">{p.campo_csrf()}{volver}<button class="btn peq sec">Nueva contraseña</button></form> '
                        f'<form method="post" action="{base}/quitar" class="enlinea">{p.campo_csrf()}<input type="hidden" name="login" value="{E(x["login"])}">'
                        '<button class="btn peq sec">Quitar</button></form>') if editar else ""
            filas.append([E(x["nombre"]), E(x["login"]), E(x["rol"]), f'<a href="https://github.com/{E(x["github"])}">@{E(x["github"])}</a>' if x["github"] else '<span class="chip warn">falta</span>',
                          (f"{x['ultimo_ingreso']:%d/%m/%Y %H:%M}" if x["ultimo_ingreso"] else "nunca") + ("" if x["activo"] else ' <span class="chip neu">cuenta inactiva</span>'), acciones])
        mostrar = ('<div class="flash ok"><b>Contraseñas iniciales.</b> Cópielas ahora: no se volverán a mostrar. Entréguelas a cada estudiante por separado.</div>'
                   + _tabla(["Estudiante", "Usuario", "Contraseña"], [[E(n), E(u), f"<code>{E(k)}</code>"] for u, n, k in claves])) if claves else ""
        fallas = f'<div class="flash bad">No se guardó nada.<ul class="lst">{"".join(f"<li>{E(x)}</li>" for x in errores)}</ul></div>' if errores else ""
        formularios = f"""<h2>Agregar o actualizar integrantes</h2><div class="card"><form method="post" action="{base}/integrantes" class="f">{p.campo_csrf()}
<label for="li">Una línea por estudiante: usuario; nombre; usuario de GitHub; rol</label>
<textarea id="li" name="lista" style="min-height:130px" placeholder="ana.perez; Ana Pérez; anaperez; Scrum Master">{E(texto)}</textarea>
<div class="mut" style="font-size:13px">Roles: {', '.join(ROLES)}. Sin rol, queda como {ROLES[0]}. Si el estudiante ya está en el grupo, se actualizan sus datos.</div>
<div><button class="btn">Guardar integrantes</button></div></form></div>
<h2>Datos del grupo</h2><div class="card"><form method="post" action="{base}" class="f">{p.campo_csrf()}<div class="campos">
<div><label for="no">Nombre del equipo</label><input id="no" type="text" name="nombre" maxlength="80" value="{E(e["nombre"])}"></div>
<div><label for="si">Sistema asignado</label>{campo_sistema}</div>
<div><label for="re">Repositorio</label><input id="re" type="text" name="repo" required value="{E(e["repo"])}"></div>
<div><label for="ac">Estado</label><select id="ac" name="activo"><option value="1">Activo</option><option value="0"{"" if e["activo"] else " selected"}>Inactivo (sin acceso para sus estudiantes)</option></select></div></div>
<div><button class="btn">Guardar datos</button></div></form></div>""" if editar else ""
        if editar and not filas:
            formularios += (f'<form method="post" action="{base}/eliminar" style="margin-top:12px">{p.campo_csrf()}'
                            '<button class="btn peligro peq">Eliminar este grupo vacío</button></form>')
        cuerpo = (_hero(f'<a href="{r}grupos">Grupos</a> · período {E(e["periodo"])}', f'{E(e["clase"])} · {E(e["codigo"])}' + (f' · {E(e["nombre"])}' if e["nombre"] else ""),
                        f'{E(nombre_sistema(caso, e["sistema"]) or "Sin sistema asignado")} · <a href="https://github.com/{E(e["repo"])}">{E(e["repo"])}</a>')
                  + fallas + mostrar + "<h2>Integrantes</h2>"
                  + _tabla(["Nombre", "Usuario", "Rol", "GitHub", "Último ingreso", ""], filas) + formularios)
        return p.responder(f'{e["clase"]} {e["codigo"]}', cuerpo, "grupos", 400 if errores else 200)

    @app.get("/grupos/<int:eid>")
    def grupo(eid):
        return ficha(equipo_o_404(eid))

    @app.post("/grupos/<int:eid>")
    def grupo_guardar(eid):
        e = equipo_o_404(eid, editar=True)
        f = request.form
        repo = f.get("repo", "").strip()
        if not re.fullmatch(r"[A-Za-z0-9-]{1,39}/[A-Za-z0-9._-]{1,100}", repo):
            p.avisar("El repositorio debe tener la forma organización/nombre.", "bad")
        elif p.q("SELECT 1 FROM sim.equipos WHERE lower(repo) = lower(%s) AND id <> %s", repo, eid):
            p.avisar("Ese repositorio ya pertenece a otro grupo.", "bad")
        else:
            p.ejecutar("UPDATE sim.equipos SET nombre = %s, sistema = %s, repo = %s, activo = %s WHERE id = %s",
                       f.get("nombre", "").strip()[:80], f.get("sistema", "").strip()[:120], repo, f.get("activo") == "1", eid)
            p.auditar("grupo_editado", f"{e['periodo']} {e['clase']} {e['codigo']}")
            p.avisar("Datos del grupo guardados.")
        return redirect(str(eid))

    @app.post("/grupos/<int:eid>/integrantes")
    def grupo_integrantes(eid):
        e = equipo_o_404(eid, editar=True)
        texto = request.form.get("lista", "")
        filas, errores = leer_integrantes(texto)
        claves = []
        if not errores:
            claves, errores = guardar_integrantes(p._con(), e, filas)
            p._con().commit()
        if errores:
            return ficha(e, errores=errores, texto=texto)
        p.auditar("integrantes_guardados", f"{e['periodo']} {e['clase']} {e['codigo']}: {', '.join(f['login'] for f in filas)}")
        # Las contraseñas van en esta respuesta (sin caché) y no en la cookie de sesión.
        return ficha(e, claves=claves)

    @app.post("/grupos/<int:eid>/quitar")
    def grupo_quitar(eid):
        e = equipo_o_404(eid, editar=True)
        login = request.form.get("login", "")
        if not p.ejecutar("DELETE FROM sim.integrantes WHERE equipo_id = %s AND login = %s RETURNING login", eid, login):
            abort(404)
        p.auditar("integrante_quitado", f"{e['periodo']} {e['clase']} {e['codigo']}: {login}")
        p.avisar(f"{E(login)} ya no está en el grupo. Puede agregarlo a otro.")
        return redirect(f"../{eid}")

    @app.post("/grupos/<int:eid>/eliminar")
    def grupo_eliminar(eid):
        e = equipo_o_404(eid, editar=True)
        if p.q("SELECT 1 FROM sim.integrantes WHERE equipo_id = %s", eid):
            p.avisar("El grupo tiene integrantes: quítelos antes de eliminarlo.", "bad")
            return redirect(f"../{eid}")
        if p.q("SELECT 1 FROM sim.citas WHERE equipo_id = %s", eid):
            p.avisar("El grupo tiene entrevistas registradas: déjelo inactivo en lugar de eliminarlo.", "bad")
            return redirect(f"../{eid}")
        p.ejecutar("DELETE FROM sim.historias WHERE equipo_id = %s", eid)
        p.ejecutar("DELETE FROM sim.equipos WHERE id = %s", eid)
        p.auditar("grupo_eliminado", f"{e['periodo']} {e['clase']} {e['codigo']}")
        p.avisar("Grupo eliminado.")
        return redirect("../../grupos")

    # ------------------------------------------------------------ períodos
    @app.post("/periodos/ver")
    def periodo_ver():
        pedido = request.form.get("periodo", "")
        if pedido in configuracion.periodos_anteriores(p._con()):
            session["periodo"] = pedido
        else:
            session.pop("periodo", None)
        return redirect("../grupos")

    @app.route("/periodos/nuevo", methods=["GET", "POST"])
    def periodo_nuevo():
        p.solo_admin()
        c, r, errores = cfg(), p.raiz(), []
        actual = str(c["periodo"])
        f = request.form
        claves = sorted(c["entregas"])
        if request.method == "POST":
            nuevo = copy.deepcopy(configuracion.sin_rubricas(c))
            nuevo.update(periodo=f.get("periodo", "").strip(), repo_prefijo=f.get("prefijo", "").strip(), repos_excluir=[])
            if nuevo.get("simulador"):
                nuevo["simulador"]["inicio"] = ""  # la primera semana es de cada período
            for k in claves:
                nuevo["entregas"][k]["fecha"] = f.get(f"fecha_{k}", "")
            errores = configuracion.validar_periodo_nuevo(c, nuevo, configuracion.periodos_anteriores(p._con()))
            if f.get("confirmar") != "1":
                errores.append("Marque la casilla de confirmación.")
            if not errores:
                quien = g.usuario["login"]
                # Primero el archivo del período que cierra: si algo falla después, no se pierde nada.
                configuracion.guardar(p._con(), f"periodo:{actual}", {"curso": configuracion.sin_rubricas(c), "rubricas": c["_rubricas"]}, quien)
                configuracion.guardar(p._con(), "curso", nuevo, quien)
                n = len(p.ejecutar("UPDATE portal.usuarios SET activo = false, version = version + 1 WHERE rol = 'estudiante' AND activo RETURNING login"))
                session.pop("periodo", None)
                p.auditar("periodo_nuevo", f"{actual} → {nuevo['periodo']}; {n} cuentas de estudiantes desactivadas")
                p.avisar(f"Período {E(nuevo['periodo'])} abierto. El {E(actual)} quedó archivado y se puede consultar aquí mismo.")
                return redirect("../grupos")
        fechas = "".join(f'<div><label for="f_{E(k)}">{E(c["_rubricas"].get(k, {}).get("nombre", k))}</label><input id="f_{E(k)}" type="date" name="fecha_{E(k)}" '
                         f'value="{E(f.get(f"fecha_{k}", ""))}" required></div>' for k in claves)
        cuerpo = (_hero(f'<a href="{r}grupos">Grupos</a>', "Abrir un período nuevo", f"El período actual es {E(actual)}, con repos <code>{E(c['repo_prefijo'])}…</code>")
                  + (f'<div class="flash bad"><ul class="lst">{"".join(f"<li>{E(x)}</li>" for x in errores)}</ul></div>' if errores else "")
                  + f"""<div class="card"><form method="post" action="" class="f">{p.campo_csrf()}<div class="campos">
<div><label for="pe">Código del período</label><input id="pe" type="text" name="periodo" required placeholder="2710" value="{E(f.get('periodo', ''))}"></div>
<div><label for="px">Prefijo de los repos</label><input id="px" type="text" name="prefijo" required placeholder="FIS_2710_" value="{E(f.get('prefijo', ''))}"></div></div>
<h3>Fechas de corte</h3><div class="campos">{fechas}</div>
<h3>Qué pasa al abrirlo</h3><ul class="lst"><li>La configuración y las rúbricas se copian del período {E(actual)}; después puede editarlas.</li>
<li>El {E(actual)} queda archivado, solo para consulta, con sus revisiones y grupos.</li>
<li>Las revisiones, incluida la programada, pasan a mirar los repos nuevos.</li>
<li>Se desactivan las cuentas de todos los estudiantes. Quien repita vuelve a tener acceso al agregarlo a un grupo.</li></ul>
<label><input type="checkbox" name="confirmar" value="1" required> Entiendo que el período {E(actual)} queda cerrado</label>
<div><button class="btn">Abrir período</button> <a class="btn sec" href="{r}grupos">Cancelar</a></div></form></div>""")
        return p.responder("Período nuevo", cuerpo, "grupos", 400 if errores else 200)

    # ------------------------------------------------------------ vista del estudiante
    @app.get("/mi-equipo")
    def mi_equipo():
        c = cfg()
        filas = p.q("""SELECT e.* FROM sim.integrantes i JOIN sim.equipos e ON e.id = i.equipo_id
                       WHERE i.login = %s AND i.periodo = %s AND e.activo""", g.usuario["login"], str(c["periodo"]))
        if not filas:
            return p.responder("Mi equipo", _hero(f"Período {E(str(c['periodo']))}", "Mi equipo")
                               + '<div class="aviso">Su cuenta no está en un grupo activo de este período. Escríbale al profesor.</div>', "mi-equipo")
        e = filas[0]
        caso = paginas_caso.publicado(e["periodo"])
        # Solo los textos escritos para estudiantes; nada más del caso debe salir en esta página.
        sistema = next((s for s in (caso or {}).get("sistemas", []) if s["id"] == e["sistema"]), None)
        textos = [x for x in ((caso or {}).get("presentacion"), (sistema or {}).get("descripcion")) if x]
        integrantes = p.q("""SELECT u.nombre, i.rol, i.github FROM sim.integrantes i JOIN portal.usuarios u USING (login)
                             WHERE i.equipo_id = %s ORDER BY u.nombre""", e["id"])
        hoy, entregas = dt.date.today(), []
        for k, v in sorted(c["entregas"].items(), key=lambda kv: kv[1]["fecha"]):
            fecha = dt.date.fromisoformat(str(v["fecha"]))
            dias = (fecha - hoy).days
            entregas.append([E(c["_rubricas"].get(k, {}).get("nombre", k)), f"{fecha:%d/%m/%Y}",
                             "cerrada" if dias < 0 else "es hoy" if dias == 0 else "falta 1 día" if dias == 1 else f"faltan {dias} días"])
        cuerpo = (_hero(f'Período {E(e["periodo"])} · clase {E(e["clase"])} · {E(e["codigo"])}', E(e["nombre"] or f'Grupo {e["codigo"]}'),
                        f'{E(nombre_sistema(caso, e["sistema"]) or "El profesor aún no ha asignado el sistema")}',
                        f'<a class="btn sec" href="https://github.com/{E(e["repo"])}">Abrir el repositorio</a>')
                  + (f'<h2>El caso</h2><div class="card">{"".join(paginas_caso._parrafos(x) for x in textos)}</div>' if textos else "")
                  + '<h2>Integrantes</h2>'
                  + _tabla(["Nombre", "Rol", "GitHub"], [[E(x["nombre"]), E(x["rol"]), f'@{E(x["github"])}' if x["github"] else "sin registrar"] for x in integrantes])
                  + "<h2>Entregas</h2>" + _tabla(["Entrega", "Fecha de corte", ""], entregas))
        return p.responder("Mi equipo", cuerpo, "mi-equipo")
