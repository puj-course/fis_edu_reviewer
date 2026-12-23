"""Doble del proveedor de IA para la copia de pruebas sin clave. Empareja por palabras: sirve para recorrer las
páginas, no para juzgar al agente. Sus respuestas llevan la marca [Doble sin IA]."""
import re
import unicodedata

COMUNES = {w[:5] for w in ("pregunta preguntan sobre como cuando donde quien quienes para esta este puede pasa cada hacen tiene tienen sistema hace misma "
                           "mismo alguien desde entre cliente dijo segun equipo debe deben").split()}


def _claves(t: str) -> set:
    plano = unicodedata.normalize("NFD", t.lower()).encode("ascii", "ignore").decode()
    return {w[:5] for w in re.findall(r"[a-z]{4,}", plano)} - COMUNES


class Doble:
    disponible = True

    def json(self, usuario, **_):
        if "ELEMENTOS DEL EQUIPO" in usuario:
            return self._comparar(usuario)
        pregunta, r = usuario.split("<<<")[1], []
        for i, cuando, estado in re.findall(r"- id: (\S+)\n  se pregunta cuando: (.*)\n.*\n.*\n  estado: (.*)", usuario):
            n = len(_claves(pregunta) & _claves(cuando))
            if n:
                r.append((n, i, "precisa" if n >= 3 or estado != "sin mencionar" else "toca"))
        r.sort(key=lambda x: -x[0])
        return {"temas": [{"id": i, "nivel": v} for _, i, v in r[:1]], "pregunta": "multiple" if pregunta.count("?") > 1 else "abierta"}

    def _comparar(self, usuario):
        hechos = re.findall(r"- id: (\S+)\n  dice el cliente: (.*)\n  requisito de referencia: (.*)", usuario)
        dicho = usuario.split("ELEMENTOS DEL EQUIPO")[0].split("LO QUE DIJO EL CLIENTE EN LA ENTREVISTA\n- ")[-1].split("\n- ") if "LO QUE DIJO" in usuario else []
        salida = []
        for n, t in re.findall(r"^(\d+)\. (.*(?:\n(?!\d+\. |>>>).*)*)", usuario.split("<<<")[1], re.M):
            mejor = max(hechos, key=lambda h: len(_claves(t) & _claves(h[1] + h[2])))
            k = len(_claves(t) & _claves(mejor[1] + mejor[2]))
            frase = max(dicho, key=lambda d: len(_claves(t) & _claves(d)), default="")
            si = len(_claves(t) & _claves(frase)) >= 2
            salida.append({"n": int(n), "hechos": [{"id": mejor[0], "nivel": "completo" if k >= 5 else "parcial"}] if k >= 3 else [],
                           "respaldo": si, "cita": " ".join(frase.split()[:20]) if si else "", "nota": "[Doble sin IA] Comparación por palabras."})
        return {"elementos": salida}

    def conversar(self, mensajes, **_):
        dicho = re.findall("«(.*?)»\n", mensajes[0]["content"].split("PARA ESTA RESPUESTA")[1])
        nombre = re.search(r"\b(?:[Ss]oy|llamo) ([A-ZÁÉÍÓÚÑ]\w+(?: [A-Z]\b)?)", mensajes[-1]["content"])
        if nombre:
            dicho.insert(0, f"Mucho gusto, {nombre[1]}.")
        return "[Doble sin IA] " + (" ".join(dicho) or "Eso no lo tengo claro. Pregúnteme algo más concreto.")
