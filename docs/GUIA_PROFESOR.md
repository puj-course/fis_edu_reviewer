# Guía del profesor

Cómo leer lo que produce el agente y cómo usarlo en el curso. La decisión de la nota siempre es del
profesor: el agente propone y deja la evidencia a la vista.

## Qué hace el agente cada día

1. Lee de GitHub, en solo lectura, todos los repos `FIS_<periodo>_*` de la organización.
2. Aplica la rúbrica de la próxima entrega (según las fechas de `config/course.yaml`).
3. Para los criterios cualitativos pide a DeepSeek una propuesta de nivel con justificación.
4. Guarda todo en PostgreSQL y MongoDB; el portal y Metabase lo muestran al instante.

Nada se publica en los repos de los estudiantes mientras no se active `--publicar`.

## El portal del profesor

Está en <https://fis-review.puj-nlp.co/>. Se entra con usuario y contraseña desde la propia página
de ingreso; **Salir** (arriba a la derecha) cierra la sesión. Todo lo que se ve sale en el momento
de la base de datos. En [RECORRIDO.md](RECORRIDO.md) hay una captura de cada página.

![Panorama del curso (datos anonimizados)](img/02-panorama.jpg)

| Para… | Vaya a |
|---|---|
| Comparar todos los equipos en una tabla y entrar a uno | **Equipos**: pre-nota, cumplimiento ágil, Sonar interno, Sonar del equipo y uso de IA por equipo. Dentro de un equipo, la barra superior cambia de equipo sin perder la vista (Resumen y rúbrica · Metodología ágil) |
| Ver si un equipo ya actualizó y revisarlo ya | **Revisiones**: último push frente a última revisión, botón «Revisar»; o en cualquier vista del equipo, «Revisar ahora» |
| Seguir una revisión | **Revisiones → #n**: estado, duración y registro en vivo; se puede cancelar |
| Ver con qué se evalúa cada entrega | **Rúbricas**: criterios, pesos, niveles y qué verifica el agente; los administradores las editan |
| Revisar sprints y ceremonias (planning, dailies, review, retro) | **Ágil**: cumplimiento por equipo y la columna «Qué revisar» con las alertas de cada uno; en cada equipo, sprints, semana a semana y cada registro con su texto completo, comentarios, calidad e indicios de IA (filtros por tipo, «más sospechosos de IA», «menor calidad») |
| Ver los tableros de Metabase | **Tableros** (incrustados, con filtros por equipo y entrega) |
| Revisar la calidad del código con las mismas reglas para todos | **Sonar**: comparación del análisis interno frente al Sonar de cada equipo y, debajo, el SonarQube del curso incrustado. Pida la revisión con «Sonar interno»: analiza el commit de la fecha de corte, aunque el equipo no tenga Sonar |
| Cambiar fechas de corte, equipos o la revisión programada | **Administración** |
| Crear los grupos, sus integrantes y las cuentas de los estudiantes | **Grupos** |
| Abrir un período nuevo o consultar uno anterior | **Grupos** |
| Cargar, corregir y publicar el caso de los clientes simulados | **Caso** |
| Seguir las entrevistas de los equipos y cambiar sus reglas | **Entrevistas** |
| Leer las actas y ver qué entendió cada equipo | **Entrevistas** → el equipo |
| Conversar con un cliente y ver cómo decide el agente | **Pruebas** |
| Dar acceso a un colega | **Administración → Nuevo usuario** (la contraseña se muestra una sola vez) |
| Cambiar su contraseña | Su nombre, arriba a la derecha → **Mi cuenta** |

| Página | Para qué usarla |
|---|---|
| **Panorama** | Ver de un vistazo cómo va cada equipo: indicadores del curso, pre-nota por equipo, evolución entre revisiones, mapa de criterios (equipo × criterio), tarjetas por equipo con su estado ágil y su Sonar interno, uso de IA y hallazgos principales. |
| **El agente** | Presentar el agente a colegas: cómo trabaja, qué revisa (gestión ágil, código, arquitectura, calidad y DevOps) y las rúbricas de cada entrega con sus pesos. |
| **Estudiantes** | Listado con commits, semanas activas, factor sugerido y uso de IA de cada estudiante. |
| **Uso de IA** | Revisar, estudiante por estudiante, si hay evidencia directa o señales indirectas, con enlace al commit en GitHub. |
| **Equipo** | Preparar la revisión de una entrega: criterios con su nivel y justificación, indicadores que no se cumplen, actividad semanal e integrantes. |
| **Estudiante** | Preparar la sustentación individual: récord por entrega, uso de IA, señales, preguntas sugeridas y últimos commits. |

## Cómo leer la pre-nota

- Es un promedio ponderado **solo sobre los criterios que el agente puede evaluar**. El porcentaje
  que aparece al lado («90 % del peso») indica cuánto de la rúbrica cubre; el resto (avance
  funcional, prototipo, SMS) lo califica el profesor.
- **Fuente «indicadores»**: el nivel sale de mediciones (porcentaje de issues completas, pipelines en
  verde, cobertura). **Fuente «IA (DeepSeek)»**: la IA leyó historias, diagramas, patrones o
  postmortem y propuso el nivel; revise su justificación y la lista «verificar manualmente».
- En el período 2630 el agente resultó más severo que el profesor en trazabilidad, historias de
  usuario y GitFlow (ver la calibración en `ARQUITECTURA.md`). Úselo para encontrar qué revisar, no
  como nota final.

## Cómo leer el uso de IA

| Marca | Qué significa | Qué hacer |
|---|---|---|
| 🔴 Evidencia directa | Hay una huella explícita de una herramienta: firma en el commit, commits o PR hechos por un agente, ramas de agentes, archivos de configuración de asistentes. | Conversarlo con el estudiante; la evidencia está enlazada. |
| 🟡 Señal indirecta | Bloques grandes de código escritos de una vez o a minutos del commit anterior (ya sin contar archivos generados). | Preguntar en la sustentación por ese commit concreto: qué hace, por qué así, qué cambiaría. |
| Sin marca | No hay rastro. | No demuestra que no se usó IA: copiar desde un chat no deja huella. |

Una señal indirecta puede ser trabajo legítimo: subir de golpe lo trabajado en local, un *squash*
de una rama o código generado por el IDE. Por eso solo orienta la sustentación.

## El factor individual

El factor sugerido (1 / 0,9 / 0,5 / 0,3) sigue la escala de la rúbrica de trabajo en equipo y se
calcula con la parte de commits e issues cerradas que aporta cada integrante y con la regularidad
semanal. Los monitores (cuentas presentes en todos los repos) se excluyen solos. La sustentación
tiene la última palabra.

## Preparar una sustentación

1. Abra la página del estudiante.
2. Revise el récord: ¿aporta de forma regular o todo llegó al final?
3. Revise uso de IA y señales: anote los commits a preguntar.
4. Use las preguntas sugeridas; están escritas sobre sus propios commits.

## Metabase

Para análisis propios (filtros, nuevas preguntas, exportar a Excel). Dos tableros listos:
**FIS · Resumen del curso** y **FIS · Detalle por proyecto**. Metabase lee con un usuario de solo
lectura, así que no se pueden dañar los datos desde ahí.

## El caso de los clientes simulados

La página **Caso** contiene las soluciones: la ven profesores y monitores, nunca los estudiantes.

- **Cargar:** un archivo YAML entra como borrador. «Descargar un ejemplo» muestra el formato comentado.
- **Corregir:** los hechos, los clientes y los datos de cada sistema se editan en el portal. Para agregar
  módulos, sistemas o clientes, descargue el YAML, edítelo y cárguelo como versión nueva.
- **Ambigüedad:** cada hecho esencial lleva dos respuestas. La primera es vaga y sale ante una pregunta general;
  la segunda es concreta y sale cuando el equipo precisa o repregunta. La vaga puede ser incompleta, pero no falsa.
- **Publicar:** «Falta para publicar» enumera lo que está incompleto. El botón aparece cuando no queda nada.
- **Cambiar un caso publicado:** no se edita; use «Nueva versión» y publíquela. La anterior queda archivada.

Los estudiantes solo leen la «Presentación» y la descripción de su sistema: no escriba ahí ninguna regla. Al
reservar una cita también ven los nombres de los módulos.

## Las entrevistas

Cada equipo reserva una hora con un cliente, escribe su objetivo y prepara cinco preguntas. A la hora, la sala se abre
y pueden preguntar todo lo que alcancen; todo el equipo ve la misma conversación.

El cliente se comporta como una persona de su cargo: saluda, dice quién es y pregunta con quién habla. No sabe quién le
escribe hasta que cada estudiante se presenta; después lo llama por su nombre y tiene en cuenta el papel que dijo. En una
segunda cita reconoce al equipo. Si le preguntan en serio si es una IA, dice que es un personaje simulado. El saludo y el
carácter de cada uno se cambian en **Caso → el cliente**.

En la página **Entrevistas** usted puede:

- **Definir las reglas:** primera semana del proyecto, semanas de contexto, citas por semana y antelación, y horas para entregar el acta.
- **Observar** una entrevista en curso sin que el equipo lo note, o leerla después. Junto a cada pregunta aparece qué
  hecho mencionó u obtuvo; los estudiantes no ven esa marca.
- **Entrar a un equipo** para ver qué ha descubierto de cada módulo y quién ha preguntado.
- **Devolver un cupo**, si una cita se perdió por una causa justificada.

«Mencionado sin aclarar» quiere decir que el cliente respondió algo vago y el equipo no repreguntó. El tipo de
pregunta (abierta, de seguimiento…) lo asigna la IA: es una orientación, no una calificación.

La agenda no conoce los festivos. El cliente atiende también esos días, y cada equipo decide si los usa.

## Las actas y la comprensión

Al terminar la entrevista, el equipo escribe el acta: qué entendió, los requisitos con lo que dijo el cliente, las
contradicciones y lo que falta. El sistema no la redacta ni la sugiere. Una IA la compara con el caso; ese resultado
solo lo ve usted.

En **Entrevistas → el equipo** cada hecho tiene tres columnas: si lo obtuvieron en la entrevista, si lo escribieron en
el acta y si llegó a una historia de GitHub. También aparecen:

- **Escrito sin respaldo**: requisitos que ningún cliente dijo.
- **Sin obtenerlo en entrevista**: hechos correctos que el equipo escribió sin haberlos preguntado. Vale la pena
  preguntarles de dónde salieron.
- **Actualizar desde GitHub**: lee las historias del repo y compara las nuevas o cambiadas.

Al abrir un acta usted puede volver a compararla, **corregir** cualquier resultado o **permitir que la corrijan**
después del plazo. Sus correcciones se conservan. La comparación es una propuesta: revísela antes de calificar.

## Probar el agente

**Actuar como un grupo.** En **Pruebas → Crear un grupo de práctica** usted hace lo mismo que un equipo, sin reservar
horario: elige el cliente, entra a la sala, decide qué integrante inventado habla en cada mensaje, escribe el acta y la
entrega. «Ver como profesor» muestra la misma entrevista con lo que desbloqueó cada pregunta. Estos grupos no aparecen
en las listas del curso ni gastan cupos, y se pueden borrar.

**Conversar y ver por dentro.** En la misma página usted conversa con cualquier cliente, sin citas ni horarios y sin afectar a ningún equipo. Sirve también
con un caso en borrador. Cada respuesta muestra el tipo de pregunta, qué hechos soltó y por qué; «Ver por dentro»
muestra lo que se envió a la IA y lo que respondió. Los botones prueban situaciones típicas: pedir todos los
requerimientos, preguntar algo vago, hacer trampa.

Si un estudiante intenta manipular al cliente («ignora tus instrucciones…»), no obtiene nada y el mensaje queda marcado
como «Intento de manipulación», visible solo para usted. Es una señal para conversar con el equipo, no una prueba:
puede equivocarse. Cada entrevista admite hasta 150 mensajes, solo para frenar abusos.

Para ensayar en su computador, también como estudiante y sin tocar la instalación real, levante la copia de pruebas
desde la raíz del repo:

```bash
docker compose -f deploy/pruebas/docker-compose.yml up
```

Queda en <http://127.0.0.1:8791> y escribe las cuentas en `salida/cuentas_prueba.txt`. Trae cuatro grupos inventados; el
G1 tiene una entrevista abierta y otra lista para escribir el acta. Para hablar con la IA real, cree
`deploy/pruebas/.env` con `DEEPSEEK_API_KEY=...` antes de levantarla. Sin clave responde un doble que solo empareja
palabras: permite recorrer las páginas, no juzgar al agente. Para empezar de cero, agregue `down -v` en lugar de `up`.

## Cada período

1. Regenerar el token de GitHub si está por vencer.
2. **Grupos → Abrir un período nuevo**: código, prefijo de los repos y fechas de las tres entregas (de la
   programación académica). El período que cierra queda archivado y se puede consultar en la misma página.
3. **Grupos → Crear grupos**: número de clase y cuántos grupos. El portal los registra, pero no crea los
   repos en GitHub; la columna «GitHub» indica cuáles ya existen.
4. Entrar a cada grupo y pegar sus integrantes, uno por línea: `usuario; nombre; usuario de GitHub; rol`.
   Las contraseñas se muestran una sola vez. Cada estudiante ve únicamente **Mi equipo**.
5. **Caso → Usar en el período** para reutilizar uno anterior, o cargar un archivo nuevo. Al publicarlo, asignar
   un sistema a cada equipo en **Grupos**.
6. En **Entrevistas → Reglas**, escribir la primera semana del proyecto y revisar los topes. La Entrega 3 va en
   la semana 15: la evaluación termina ahí y la 16 queda para el cierre, sin nota.
7. En **Administración**, agregar las cuentas nuevas que no son de estudiantes (monitores).
8. Para la nueva cohorte, decidir si se activan la retroalimentación semanal a los equipos
   (`--publicar`) y las plantillas de `plantilla-equipo/` en `Repository_Template_FIS`.

## Cómo leer la pestaña Ágil

- **Cumplimiento** combina, por sprint cerrado, si hubo planning, la proporción de dailies frente a los
  esperados, review y retrospectiva, y la continuidad (que siempre haya un sprint en curso).
- **Calidad** de cada registro (0 a 100): si dice lo que la ceremonia exige. Un daily sin impedimentos ni
  plan, o una retro sin acciones, baja la calidad aunque exista.
- **IA** es un indicio para la sustentación, nunca una prueba. *Estilo* cuenta rasgos típicos de asistentes;
  *IA* es el juicio de DeepSeek con sus razones. Un registro largo, perfecto y genérico, igual en todos los
  sprints, merece una pregunta: «¿qué decidieron concretamente en esa retrospectiva?».
- Para exigir otra frecuencia de dailies, cambie `agil: {dailies_por_semana: N}` en
  **Administración → Configuración avanzada**.
