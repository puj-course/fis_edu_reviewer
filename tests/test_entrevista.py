"""Entrevistas: agenda, turnos con el cliente simulado y que las soluciones no lleguen ni al modelo ni al equipo."""
import datetime as dt
import json
import re
import threading

import pytest

from reviewer import caso, configuracion, entrevista as en
from tests.test_caso import cargar, ejemplo
from tests.test_grupos import Navegador, app, con_base, crear, sql  # noqa: F401

PREGUNTAS = "\n".join(f"Pregunta {i}" for i in range(5))


class IA:
    """Doble del proveedor: guarda lo que recibe y devuelve lo programado."""
    disponible = True

    def __init__(self, temas=(), texto="Pues le cuento…", falla=None):
        self.temas, self.texto, self.falla, self.selector, self.cliente = list(temas), texto, falla, [], []

    def json(self, usuario, sistema="", **_):
        self.selector.append(usuario)
        if self.falla:
            raise RuntimeError(self.falla)
        return {"temas": [{"id": i, "nivel": n} for i, n in self.temas], "pregunta": "abierta"}

    def conversar(self, mensajes, **_):
        self.cliente.append(mensajes)
        return self.texto


# ---------------------------------------------------------------- sin base
def test_franjas_dentro_del_horario_y_en_el_futuro():
    marta = ejemplo()["clientes"][0]  # martes 08:00-12:00 y jueves 14:00-17:00
    horas = en.franjas(marta, dt.datetime(2027, 2, 2, 9, 30), 7)
    assert [f"{x:%d %H:%M}" for x in horas] == ["02 10:00", "02 11:00", "04 14:00", "04 15:00", "04 16:00", "09 08:00", "09 09:00", "09 10:00", "09 11:00"]
    assert en.franjas({**marta, "duracion": 45}, dt.datetime(2027, 2, 4, 0, 0), 0)[-1] == dt.datetime(2027, 2, 4, 16, 15)


def test_semanas_del_proyecto():
    r = {**en.REGLAS, "inicio": "2027-01-27"}
    assert [en.semana(r, dt.date(2027, 1, d)) for d in (24, 25, 31)] == [0, 1, 1]
    assert en.en_semestre(r, dt.date(2027, 5, 16)) and not en.en_semestre(r, dt.date(2027, 5, 17))  # semana 16 y 17
    assert (en.etapa(r, 3), en.etapa(r, 4)) == ("contexto", "requerimientos")
    assert en.en_semestre(en.REGLAS, dt.date(1999, 1, 1))


def test_reglas_configurables():
    cfg = configuracion.desde_yaml()
    assert configuracion.validar_curso(cfg) == []
    for malo in ({"citas_por_semana": 0}, {"citas_por_semana": "3"}, {"tope": 1}, {"inicio": "ayer"}, [], {"semanas": True}):
        assert configuracion.validar_curso({**cfg, "simulador": malo}), malo


def turno(ia, pregunta="¿Cuántas puede tener una persona?", niveles=None, cliente="C1", previa=(), integrantes=()):
    return en.responder(ejemplo(), "S1", cliente, niveles or {}, list(previa), pregunta, list(integrantes), ia)


def test_pregunta_general_solo_saca_la_respuesta_vaga():
    ia = IA([("S1-RN-01", "toca")])
    assert turno(ia)["hechos"] == [("S1-RN-01", "mencionado")]
    h = ejemplo()["hechos"][0]
    papel = ia.cliente[0][0]["content"]
    assert h["respuesta_vaga"] in papel and h["lo_que_dice"] not in papel
    ia = IA([("S1-RN-01", "precisa")])
    assert turno(ia)["hechos"] == [("S1-RN-01", "obtenido")] and h["lo_que_dice"] in ia.cliente[0][0]["content"]


def test_un_hecho_sin_respuesta_vaga_se_obtiene_al_tocarlo():
    assert turno(IA([("S1-FU-01", "toca")]))["hechos"] == [("S1-FU-01", "obtenido")]


def test_el_servidor_descarta_lo_que_el_cliente_no_sabe_y_limita_por_turno():
    # S1-EX-01 lo sabe C2; el resto no existe o viene mal formado.
    ia = IA([("S1-EX-01", "precisa"), ("X", "precisa"), (None, "precisa"), ([], "toca")])
    assert turno(ia)["hechos"] == []
    ia = IA([("S1-RN-01", "precisa"), ("S1-RN-01", "toca"), ("S1-RN-02", "raro"), ("S1-NF-01", "precisa")])
    assert turno(ia)["hechos"] == [("S1-RN-01", "obtenido"), ("S1-RN-02", "mencionado")]


def test_la_solucion_nunca_sale_hacia_el_proveedor():
    c = ejemplo()
    for cliente in ("C1", "C2"):
        ia = IA([(h["id"], "precisa") for h in en.temas_de(c, "S1", cliente)][:2])
        turno(ia, cliente=cliente)
        enviado = json.dumps([ia.selector, ia.cliente], ensure_ascii=False)
        assert not [h["id"] for h in c["hechos"] if h["referencia"] in enviado]
        # Quien conversa solo recibe lo desbloqueado en este turno.
        papel = json.dumps(ia.cliente, ensure_ascii=False)
        assert sum(h["lo_que_dice"] in papel for h in c["hechos"]) == 2


def test_recuerda_lo_ya_contado_y_no_lo_que_solo_menciono():
    ia = IA()
    turno(ia, niveles={"S1-RN-01": "obtenido", "S1-RN-02": "mencionado"})
    papel = ia.cliente[0][0]["content"]
    h = {x["id"]: x for x in ejemplo()["hechos"]}
    assert h["S1-RN-01"]["lo_que_dice"] in papel and h["S1-RN-02"]["lo_que_dice"] not in papel


def test_los_nombres_de_los_estudiantes_no_salen():
    gente = [{"login": "ana.perez", "nombre": "Ana Pérez Rojas", "github": "anaperez9"}]
    ia = IA(texto="Mucho gusto, Estudiante A.")
    r = turno(ia, "Hola, soy Ana Pérez (anaperez9, ana.perez@x.edu.co)", integrantes=gente, previa=[{"de": "equipo", "texto": "Soy Ana Pérez Rojas"}])
    enviado = json.dumps([ia.selector, ia.cliente], ensure_ascii=False)
    assert "Ana" not in enviado and "anaperez" not in enviado
    assert r["texto"] == "Mucho gusto, Ana."


def test_saludo_segun_la_hora_y_el_cargo():
    marta, oscar = ejemplo()["clientes"]
    assert en.saludo(marta, dt.datetime(2027, 2, 2, 8)) == f"Buenos días. {marta['saludo']}"
    assert en.saludo(oscar, dt.datetime(2027, 2, 2, 15)) == "Buenas tardes, sigan. Soy Óscar Peña, jefe de mantenimiento. ¿Con quién tengo el gusto?"
    assert "otra vez" in en.saludo(marta, dt.datetime(2027, 2, 2, 19), conocidos=True)


def test_el_cliente_sabe_solo_los_nombres_que_le_dijeron():
    gente = [{"login": "ana", "nombre": "Ana María Pérez Gómez", "github": None}, {"login": "luz.rojas", "nombre": "Luz Rojas", "github": None}]

    def papel(pregunta, previa=(), quien="ana"):
        ia = IA()
        en.responder(ejemplo(), "S1", "C1", {}, list(previa), pregunta, gente, ia, quien=quien)
        enviado = json.dumps([ia.selector, ia.cliente], ensure_ascii=False)
        assert not [x for x in ("Ana", "ana p", "Pérez", "Luz") if x in enviado]
        return ia.cliente[0][0]["content"], ia.cliente[0][-1]["content"]
    p, _ = papel("¿Cómo prestan?")
    assert "no ha dicho su nombre" in p and "Es lo primero que te dicen" in p and "Estudiante" not in p
    for presentacion in ("Soy Ana Pérez, Scrum Master", "hola, soy ana perez", "Ana, mucho gusto"):
        p, dicho = papel(presentacion)
        assert "Te escribe Estudiante A" in p and "Estudiante A" in dicho, presentacion
    antes = [{"de": "equipo", "login": "ana", "texto": "Soy Ana"}, {"de": "cliente", "login": "", "texto": "Mucho gusto"}]
    p, _ = papel("¿Y la luz del taller?", antes, "luz.rojas")
    assert "nombres de: Estudiante A." in p and "primera vez que interviene" in p
    assert papel("¿Y la luz del taller?", antes, "luz.rojas")[1] == "¿Y la luz del taller?"


def test_un_estudiante_que_se_llama_como_un_cliente_no_se_confunde():
    ia = IA()
    turno(ia, "¿Eso lo decide Óscar?", integrantes=[{"login": "o", "nombre": "Óscar Ruiz", "github": None}])
    assert ia.cliente[0][-1]["content"] == "¿Eso lo decide Óscar?"


def test_cuenta_su_problema_al_comienzo_y_no_olvida_la_presentacion():
    apertura = ejemplo()["sistemas"][0]["por_cliente"]["C1"]["apertura"]
    ia = IA()
    turno(ia, "Hola")
    assert "Cuéntalo una sola vez" in ia.cliente[0][0]["content"] and apertura in ia.cliente[0][0]["content"]
    larga = [{"de": "equipo" if n % 2 else "cliente", "texto": f"m{n}"} for n in range(100)]
    turno(ia, "Sigamos", previa=larga)
    enviados = [m["content"] for m in ia.cliente[1][1:-1]]
    assert len(enviados) == en.MEMORIA and enviados[:6] == [f"m{n}" for n in range(6)] and enviados[-1] == "m99"
    assert "Cuéntalo una sola vez" not in ia.cliente[1][0]["content"]


@pytest.mark.parametrize("ia", [IA(falla="500"), IA(texto="")])
def test_una_falla_del_proveedor_no_inventa_respuesta(ia):
    with pytest.raises(en.FalloIA):
        turno(ia)


# ---------------------------------------------------------------- con base
@pytest.fixture
def curso(app, monkeypatch):
    """Caso publicado, dos equipos con sistema y una estudiante en cada uno."""
    profe, clave = crear(app)
    cargar(profe)
    profe.post("/casos/1/publicar", confirmar="1")
    for i in (1, 2):
        profe.post(f"/grupos/{i}", repo=f"puj-course/FIS_2630_1204_G{i}", sistema="S1", activo="1")
    luis = re.search(r"<code>([^<]+)</code>", profe.post("/grupos/2/integrantes", lista="luisa.gil; Luisa Gil").text).group(1)
    return profe, Navegador(app, "ana.perez", clave), Navegador(app, "luisa.gil", luis)


def libre(nav, n=0, cliente="C1"):
    return re.findall(r'href="\?hora=([^#"]+)#datos"', nav.get(f"/entrevistas/reservar/{cliente}").text)[n]


def reservar(nav, hora, cliente="C1", **cambios):
    return nav.post(f"/entrevistas/reservar/{cliente}", **{"hora": hora, "modulo": "01", "objetivo": "Entender los préstamos", "preguntas": PREGUNTAS, "enterados": "1", **cambios})


def mover(cid, minutos):
    """Corre la cita para que haya empezado hace `minutos`."""
    sql(f"UPDATE sim.citas SET inicio = now() - interval '{minutos} min', fin = now() + interval '{60 - minutos} min', cierre = now() + interval '{60 - minutos} min' WHERE id = {cid} RETURNING id")


@con_base
def test_reglas_de_la_reserva(curso):
    profe, ana, luisa = curso
    hora = libre(ana)
    for malo in ({"preguntas": "una\nuna\nuna\nuna\nuna"}, {"objetivo": "corto"}, {"enterados": ""}, {"hora": "2020-01-01T08:00"}, {"hora": "x"}, {"modulo": "99"}):
        r = reservar(ana, malo.get("hora", hora), **{k: v for k, v in malo.items() if k != "hora"})
        assert r.status_code == 400, malo
        assert malo.get("preguntas", PREGUNTAS) in r.text  # lo escrito no se pierde
    assert reservar(ana, hora).headers["Location"] == "../1"
    r = reservar(luisa, hora)
    assert r.status_code == 400 and "Otro equipo" in r.text and "Entender los préstamos" in r.text
    assert hora not in re.findall(r'href="\?hora=([^#"]+)#', luisa.get("/entrevistas/reservar/C1").text)
    assert ana.get("/entrevistas/reservar/C9").status_code == 404
    # Al cancelar, la hora vuelve a quedar libre.
    sql("UPDATE sim.citas SET inicio = inicio + interval '7 days', fin = fin + interval '7 days', cierre = cierre + interval '7 days' RETURNING id")
    ana.post("/entrevistas/1/cancelar")
    assert sql("SELECT cancelada IS NOT NULL FROM sim.citas") == [(True,)]


@con_base
def test_tope_semanal_y_cupo_devuelto(curso):
    _, ana, _ = curso
    horas = [dt.datetime.fromisoformat(x) for x in re.findall(r'href="\?hora=([^#"]+)#datos"', ana.get("/entrevistas/reservar/C1").text)]
    semana = en.lunes(horas[0].date())
    iguales = [h for h in horas if en.lunes(h.date()) == semana]
    if len(iguales) < 4:
        semana = en.lunes(iguales[-1].date()) + dt.timedelta(days=7)
        iguales = [h for h in horas if en.lunes(h.date()) == semana]
    for h in iguales[:3]:
        assert reservar(ana, f"{h:%Y-%m-%dT%H:%M}").status_code == 302
    r = reservar(ana, f"{iguales[3]:%Y-%m-%dT%H:%M}")
    assert r.status_code == 400 and "máximo" in r.text
    sql("UPDATE sim.citas SET devuelta = true WHERE id = 1 RETURNING id")
    assert reservar(ana, f"{iguales[3]:%Y-%m-%dT%H:%M}").status_code == 302


@con_base
def test_dos_equipos_a_la_vez_no_toman_la_misma_hora(curso):
    _, ana, luisa = curso
    hora, codigos = libre(ana), []
    hilos = [threading.Thread(target=lambda n=n: codigos.append(reservar(n, hora).status_code)) for n in (ana, luisa)]
    [h.start() for h in hilos], [h.join() for h in hilos]
    assert sorted(codigos) == [302, 400] and sql("SELECT count(*) FROM sim.citas") == [(1,)]


@con_base
def test_cancelar_tarde(curso):
    profe, ana, _ = curso
    reservar(ana, libre(ana))
    sql("UPDATE sim.citas SET inicio = now() + interval '3 hours', fin = now() + interval '4 hours', cierre = now() + interval '4 hours' RETURNING id")
    assert "Cancelar la cita" not in ana.get("/entrevistas/1").text
    ana.post("/entrevistas/1/cancelar")
    assert sql("SELECT cancelada FROM sim.citas") == [(None,)]
    profe.post("/entrevistas/1/cancelar")
    assert sql("SELECT cancelada IS NOT NULL FROM sim.citas") == [(True,)]


@con_base
def test_entrevista_completa(curso, monkeypatch):
    profe, ana, luisa = curso
    ia = IA([("S1-RN-01", "toca")])
    monkeypatch.setattr(en, "DeepSeek", lambda: ia)
    reservar(ana, libre(ana))
    # Antes de la hora no se puede hablar.
    assert "La sala abre" in ana.get("/entrevistas/1").text
    ana.post("/entrevistas/1/preguntar", texto="Hola")
    assert sql("SELECT count(*) FROM sim.mensajes") == [(0,)]
    mover(1, 5)
    # El profesor observa sin abrir la sala ni preguntar.
    profe.get("/entrevistas/1")
    assert sql("SELECT count(*) FROM sim.mensajes") == [(0,)]
    ana.get("/entrevistas/1"), ana.get("/entrevistas/1")
    (de, texto), = sql("SELECT de, texto FROM sim.mensajes")  # saluda una sola vez, dice quién es y pregunta con quién habla
    assert de == "cliente" and texto.startswith("Buen") and texto.endswith(ejemplo()["clientes"][0]["saludo"])
    assert profe.post("/entrevistas/1/preguntar", texto="Hola").status_code == 404
    # Vago primero; al repreguntar, concreto. Sin límite de preguntas.
    ana.post("/entrevistas/1/preguntar", texto="¿Cómo prestan <b>bicis</b>?")
    ia.temas, ia.texto = [("S1-RN-01", "precisa")], "Si no la devuelve, no le presto otra."
    ana.post("/entrevistas/1/preguntar", texto="¿Qué es estar al día?")
    ia.temas = []
    for i in range(6):
        ana.post("/entrevistas/1/preguntar", texto=f"Otra {i}")
    assert sql("SELECT hecho, nivel FROM sim.hechos_obtenidos ORDER BY mensaje_id") == [("S1-RN-01", "mencionado"), ("S1-RN-01", "obtenido")]
    assert [m["role"] for m in ia.cliente[1]] == ["system", "assistant", "user", "assistant", "user"]
    vista = ana.get("/entrevistas/1/conversacion").text
    assert "no le presto otra" in vista and "&lt;b&gt;bicis" in vista and "http-equiv" in vista
    assert "S1-RN-01" not in vista and "mencionado" not in vista
    assert "S1-RN-01" in profe.get("/entrevistas/1/conversacion").text
    # Otro equipo no ve nada de esta cita.
    for ruta in ("/entrevistas/1", "/entrevistas/1/conversacion"):
        assert luisa.get(ruta).status_code == 404
    for ruta in ("preguntar", "terminar", "cancelar"):
        assert luisa.post(f"/entrevistas/1/{ruta}", texto="x", confirmar="1").status_code == 404
    # El profesor ve la matriz; los estudiantes no.
    pagina = profe.get("/simulador/1").text
    assert "obtenido" in pagina and "Ana Pérez" in pagina and profe.get("/simulador").status_code == 200
    for ruta in ("/simulador", "/simulador/1"):
        assert ana.get(ruta).status_code == 403
    assert ana.post("/simulador/citas/1/devolver").status_code == 403
    # Cerrada: se consulta, pero no se pregunta más.
    ana.post("/entrevistas/1/terminar", confirmar="1")
    n = sql("SELECT count(*) FROM sim.mensajes")
    ana.post("/entrevistas/1/preguntar", texto="Una más")
    assert sql("SELECT count(*) FROM sim.mensajes") == n
    assert "Entrevista cerrada" in ana.get("/entrevistas/1/conversacion").text


@con_base
def test_en_la_segunda_cita_el_cliente_los_reconoce(curso, monkeypatch):
    _, ana, _ = curso
    ia = IA()
    monkeypatch.setattr(en, "DeepSeek", lambda: ia)
    reservar(ana, libre(ana))
    mover(1, 5)
    ana.post("/entrevistas/1/preguntar", texto="Soy Ana")
    sql("INSERT INTO sim.citas (equipo_id, periodo, sistema, cliente, inicio, fin, cierre, objetivo, preguntas, creada_por) SELECT equipo_id, periodo, sistema, cliente, "
        "now() - interval '1 min', now() + interval '59 min', now() + interval '59 min', objetivo, preguntas, creada_por FROM sim.citas RETURNING id")
    sql("UPDATE sim.citas SET cerrada = now() WHERE id = 1 RETURNING id")
    n = sql("SELECT max(id) FROM sim.citas")[0][0]
    ana.post(f"/entrevistas/{n}/preguntar", texto="Hola otra vez")
    assert "verlos otra vez" in ana.get(f"/entrevistas/{n}/conversacion").text
    assert "Cuéntalo una sola vez" in ia.cliente[0][0]["content"] and "Cuéntalo una sola vez" not in ia.cliente[1][0]["content"]


@con_base
def test_se_cierra_sola_a_la_hora(curso, monkeypatch):
    _, ana, _ = curso
    monkeypatch.setattr(en, "DeepSeek", lambda: IA())
    reservar(ana, libre(ana))
    sql("UPDATE sim.citas SET inicio = now() - interval '61 min', fin = now() - interval '1 min', cierre = now() - interval '1 min' RETURNING id")
    ana.post("/entrevistas/1/preguntar", texto="¿Sigue ahí?")
    assert sql("SELECT count(*) FROM sim.mensajes") == [(0,)]
    assert "no asistieron" in ana.get("/entrevistas").text


@con_base
def test_si_falla_la_ia_se_repone_el_tiempo_y_no_gasta_cupo(curso, monkeypatch):
    _, ana, _ = curso
    monkeypatch.setattr(en, "DeepSeek", lambda: IA(falla="503"))
    reservar(ana, libre(ana))
    mover(1, 5)
    ana.post("/entrevistas/1/preguntar", texto="¿Hola?")
    assert sql("SELECT estado FROM sim.mensajes WHERE de = 'equipo'") == [("fallido",)]
    assert sql("SELECT cierre > fin, ocupada FROM sim.citas") == [(True, None)]
    assert "no pudo responder" in ana.get("/entrevistas/1/conversacion").text
    sql("UPDATE sim.citas SET cerrada = now() RETURNING id")
    assert "falló el servicio" in ana.get("/entrevistas").text and "semana: 0 de" in ana.get("/entrevistas").text


@con_base
def test_una_pregunta_a_la_vez(curso, monkeypatch):
    _, ana, _ = curso
    monkeypatch.setattr(en, "DeepSeek", lambda: IA())
    reservar(ana, libre(ana))
    mover(1, 5)
    sql("UPDATE sim.citas SET ocupada = now() RETURNING id")
    r = ana.post("/entrevistas/1/preguntar", texto="Mi pregunta larga")
    assert r.status_code == 400 and "Mi pregunta larga" in r.text
    sql("UPDATE sim.citas SET ocupada = now() - interval '4 min' RETURNING id")
    assert ana.post("/entrevistas/1/preguntar", texto="Mi pregunta larga").status_code == 302


@con_base
def test_grupo_con_entrevistas_no_se_elimina(curso):
    profe, ana, _ = curso
    reservar(ana, libre(ana))
    profe.post("/grupos/1/quitar", login="ana.perez")
    assert ana.get("/entrevistas/1").status_code == 404
    profe.post("/grupos/1/eliminar")
    assert sql("SELECT count(*) FROM sim.equipos WHERE id = 1") == [(1,)]


@con_base
def test_reglas_y_semanas_desde_el_portal(curso):
    profe, ana, _ = curso
    buenas = {**{k: str(v) for k, v in en.REGLAS.items()}, "citas_por_semana": "1", "inicio": dt.date.today().isoformat()}
    assert ana.post("/simulador/reglas", **buenas).status_code == 403
    profe.post("/simulador/reglas", **{**buenas, "semanas": "x"})
    assert "Falta la fecha" in profe.get("/simulador").text
    profe.post("/simulador/reglas", **buenas)
    assert "Entrevistas por semana" in profe.get("/simulador").text
    assert "Semana 1 de 16 · contexto" in ana.get("/entrevistas").text and "0 de 1" in ana.get("/entrevistas").text
    # Fuera de las semanas del proyecto no hay horas.
    profe.post("/simulador/reglas", **{**buenas, "inicio": "2020-01-01"})
    assert "No hay horas" in ana.get("/entrevistas/reservar/C1").text
    # Cada período define su propia fecha de inicio.
    profe.post("/periodos/nuevo", periodo="2710", prefijo="FIS_2710_", confirmar="1", fecha_entrega1="2027-03-05", fecha_entrega2="2027-04-16", fecha_entrega3="2027-05-21")
    assert sql("SELECT valor->'simulador'->>'inicio', valor->'simulador'->>'citas_por_semana' FROM portal.config WHERE clave = 'curso:fis'") == [("", "1")]
