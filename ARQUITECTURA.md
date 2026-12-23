# Arquitectura del agente revisor FIS

## En una frase

Un proceso en Python lee de GitHub todo lo que hicieron los equipos, lo compara contra las
rúbricas del curso, le pide a DeepSeek el juicio de los criterios cualitativos, guarda el
resultado en PostgreSQL y MongoDB, y Metabase lo muestra en dos tableros para el profesor.

## Diagrama

```
                       ┌────────────────────────── GitHub (org puj-course) ───────────────────────────┐
                       │  FIS_2630_1204_G1 … G4: commits, ramas, issues, milestones, PRs, revisiones,  │
                       │  Actions, releases, Wiki, tablero Projects                                     │
                       └───────────────▲───────────────────────────────────────────────────────────────┘
                                       │ solo lectura (REST + GraphQL, token FIS_GH_TOKEN)
┌──────────────────────── servidor (Docker Compose, proyecto "fis") ──────────────────────────────────────┐
│                                                                                                          │
│  ┌──────────── revisor (python) ─────────────┐        ┌──────────── DeepSeek API ───────────┐           │
│  │ cada 24 h:                                 │  HTTPS │ deepseek-flash, salida JSON          │           │
│  │ 1. collect.py   junta evidencia            │───────▶│ recibe textos con alias              │           │
│  │ 2. checks.py    indicadores por criterio   │◀───────│ (Estudiante A, B…), nunca nombres    │           │
│  │ 3. qualitative  IA: criterios y preguntas  │        └──────────────────────────────────────┘           │
│  │ 4. report.py    informes Markdown/HTML     │                                                           │
│  │ 5. store.py     guarda en las dos bases    │                                                           │
│  └───────┬───────────────────────┬────────────┘                                                           │
│          │ psycopg                │ pymongo                                                               │
│  ┌───────▼──────────────┐  ┌──────▼────────────────┐   ┌──────────── metabase ─────────────┐             │
│  │ postgres:16          │  │ mongo:7                │   │ v0.64.6, en español                │             │
│  │  base fis            │  │  base fis              │   │ lee fis.* con usuario fis_lectura  │◀── profesor │
│  │   esquema fis.*      │◀─┼──────────────────────────────│ guarda su config en base metabase │   :3000     │
│  │  base metabase       │  │  revisiones            │   └────────────────────────────────────┘             │
│  └──────────────────────┘  │  evidencias            │                                                     │
│                            └────────────────────────┘   volumen informes: /datos/<fecha>/…/profesor.md    │
└──────────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

## Varias asignaturas

El mismo agente revisa varias asignaturas (por ejemplo *Fundamentos de Ingeniería de Software* y *Bases de
Datos*). Cada una tiene su organización, prefijo de repos, período, entregas, rúbricas, cuentas excluidas y
revisión programada, guardadas en `portal.config` como `curso:<id>` y `rubrica:<id>:<entrega>`; la lista está
en `asignaturas`. Cada revisión (`fis.revisiones.asignatura`) y cada solicitud (`portal.solicitudes.asignatura`)
sabe a qué asignatura pertenece. En el portal, el selector de la barra superior filtra todas las páginas.

Cada rúbrica puede declarar su **período y alcance** en la sección `evaluacion`: `desde` (fecha,
`corte_anterior` o nada para toda la historia), `ramas`, `rutas` (carpetas donde se busca el código y los
scripts) y `que_se_evalua` (texto para el profesor y los estudiantes). Con `desde`, los commits, PR e issues
fuera de la ventana no cuentan; los archivos se revisan siempre en la fecha de corte.

Verificaciones propias de Bases de Datos: `modelo_datos`, `scripts_sql`, `consultas_sql` y `migraciones`.

## Reportes consolidados (`reviewer/reportes.py`)

Pestaña **Reportes**: curso, equipo y estudiante, cada uno como página y en PDF (reportlab). La versión para
el profesor trae todo; la de estudiantes es formativa (nivel por criterio, qué falta, preguntas guía y su
actividad), sin factor individual, señales ni preguntas de sustentación.

## Cómo funciona una revisión

1. **Descubrir repos.** Lista los repos de `puj-course` que empiezan por `repo_prefijo`
   (`FIS_2630_`), omitiendo los archivados y los de `repos_excluir`.
2. **Elegir la entrega.** `ENTREGA=auto` toma la próxima fecha de `config/course.yaml`. La
   evidencia se corta en esa fecha (fin del día, hora de Bogotá); antes de la fecha se usa "hoy".
3. **Recolectar** (`reviewer/collect.py`), unas 150 llamadas por repo:
   commits de `main` y `develop` con autor, fecha y tamaño; árbol de archivos; README, docs,
   Dockerfile, Compose y archivos de build; issues con labels, asignados, milestone y sub-issues;
   PRs con ramas y aprobaciones; milestones; workflows y sus ejecuciones; releases y tags; páginas
   de la Wiki (clonando su repo git); campos del tablero Projects; medidas públicas de SonarCloud.
4. **Verificar** (`reviewer/checks.py`): 29 verificaciones deterministas, cada una con
   indicadores "cumple / no cumple / informativo" y, cuando la rúbrica es numérica (porcentaje de
   issues, número de pipelines, cobertura), el nivel exacto que le corresponde.
5. **Juicio de IA** (`reviewer/qualitative.py`), solo en los criterios marcados `asistido`:
   DeepSeek recibe la descripción de los niveles, los indicadores y extractos de los documentos,
   y devuelve nivel, puntaje, justificación, preguntas guía para el equipo y lo que el profesor
   debe verificar a mano. Después genera 3 preguntas de sustentación por estudiante a partir de
   sus propios commits.
6. **Aporte individual y señales**: commits, semanas activas, issues cerradas, PRs y revisiones
   por integrante, con un factor sugerido (1 / 0.9 / 0.5 / 0.3) como el de su rúbrica. Señales:
   commits de más de 800 líneas, trabajo concentrado en las 48 h previas, commits sin issue,
   firmas de asistentes de IA, correos sin vincular y texto que intenta manipular al revisor.
7. **Guardar**: Markdown y HTML en el volumen `informes`, filas en PostgreSQL y documentos en
   MongoDB.

## Qué guarda cada base

**PostgreSQL** (base `fis`, esquema `fis`): lo que se consulta y grafica.

| Tabla | Una fila por | Uso |
|---|---|---|
| `corridas` | ejecución del revisor | historial |
| `revisiones` | equipo × entrega × corrida | pre-nota y cobertura del peso |
| `criterios` | criterio de la rúbrica | nivel y puntaje final, el de los indicadores, justificación de la IA |
| `indicadores` | indicador medido | qué se cumple y qué no |
| `aporte` | integrante | métricas individuales y factor sugerido |
| `senales` | señal de proceso | a quién preguntar y sobre qué |
| `preguntas` | pregunta de sustentación | guion para la sustentación oral |
| `commits`, `issues`, `pull_requests`, `pipelines`, `milestones` | hecho del repo | foto actual de cada repo (se reemplaza en cada corrida) |

Las vistas `v_*` devuelven siempre la revisión más reciente de cada equipo y entrega; los
tableros consultan las vistas. Las tablas de revisión acumulan historia: cada corrida agrega
filas, así se puede ver la evolución semana a semana.

**MongoDB** (base `fis`): lo que no cabe bien en tablas.

- `revisiones`: el resultado completo de cada revisión, tal como lo produjo el agente.
- `evidencias`: la evidencia cruda por repo y fecha de corte (textos de issues, documentos,
  Wiki, workflows). Sirve para auditar una nota o reprocesar con otra rúbrica sin volver a GitHub.

## Tableros en Metabase (colección "FIS")

- **FIS · Resumen del curso** (filtro: entrega): pre-nota por equipo, matriz de puntaje por
  criterio y equipo, actividad comparada (commits, % conventional commits, % commits con issue,
  historias, PRs fusionados, pipelines en verde), commits por semana y aporte de cada integrante.
- **FIS · Detalle por proyecto** (filtros: equipo, entrega): criterios con su nivel, fuente y
  justificación de la IA; indicadores que no se cumplen; señales de proceso; aporte individual;
  commits por semana e integrante; historias por milestone; preguntas de sustentación; pipelines.

Metabase lee con el usuario `fis_lectura`, que solo tiene `SELECT` sobre el esquema `fis`.

## Calidad del código con Sonar (`collect._sonar` y `checks.sonar`)

El agente **no ejecuta análisis**: la rúbrica evalúa que el equipo integró Sonar en su pipeline, así que
lee los análisis que ese pipeline produjo. Encuentra la clave del proyecto (`sonar.projectKey` o, si
no aparece, `<org>_<repo>` y `<repo>`) y consulta, en SonarCloud y en el SonarQube del curso si
`FIS_SONAR_URL` está definido:

- medidas: cobertura, bugs, vulnerabilidades, code smells, security hotspots, duplicación, deuda
  técnica, calificaciones de mantenibilidad, fiabilidad y seguridad, líneas de código;
- el **quality gate** y las condiciones que fallan;
- el historial de **análisis** hasta la fecha de corte (cuántos, en cuántos días, el último), para ver
  si Sonar corre de forma continua o solo se ejecutó una vez antes de la entrega;
- qué pipelines del repo ejecutan Sonar y si su última ejecución fue exitosa.

El resultado queda en `fis.sonar` (una fila por repo) y en el portal: tabla en el Panorama y en cada equipo.

### Análisis interno con el SonarQube del curso (`reviewer/sonar_interno.py`)

Para la revisión interna del profesor, el stack incluye un **SonarQube Community** propio
(servicio `sonarqube`, base `sonar` en el mismo PostgreSQL, publicado solo dentro del portal en
`/sonar/`). Cuando una revisión se pide con «Sonar interno», el agente:

1. descarga el repo del equipo **en el commit de la fecha de corte** (clon superficial, en una
   carpeta temporal que se borra al terminar);
2. ignora la configuración de Sonar que traiga el equipo y analiza todo el código con el **perfil
   común del curso** (proyecto `fis-interno_<repo>`);
3. espera a que SonarQube procese el informe y guarda medidas, quality gate y problemas en
   `fis.sonar_interno`, con el commit analizado.

El código de los estudiantes **no se ejecuta**: no se compila, no se instalan dependencias y el
escáner corre sin las credenciales del agente (solo con el token de análisis). Por eso no mide
cobertura y las reglas de Java que requieren bytecode no aplican. `deploy/sonar_setup.py` cambia la
contraseña inicial del administrador, genera el token del agente y deja la lectura sin segunda
cuenta, porque a SonarQube solo se llega con sesión del portal.

## Metodología ágil: sprints y ceremonias (`reviewer/agil.py`)

Los equipos registran sus ceremonias como issues («Sprint Planning 2», «Daily 19/08», «Retrospectiva 1»…); un
daily puede ser un issue por día o un comentario dentro de un issue del sprint. El agente:

1. lee las **fechas reales de cada sprint** del campo de iteración del tablero (Projects) y, si no existe,
   las deduce de las ceremonias;
2. descarga el texto completo y **los comentarios** de cada issue de ceremonia;
3. calcula por sprint si hubo planning, cuántos dailies hubo frente a los esperados
   (`agil.dailies_por_semana` en la configuración, 3 por defecto), review y retrospectiva, y si **siempre
   hubo un sprint en curso** (días hábiles sin sprint);
4. mide la **calidad** de cada registro: el daily dice qué se hizo, qué se hará e impedimentos; el planning
   trae objetivo, historias, estimación y responsables; la review, incremento, historias terminadas y
   retroalimentación; la retro, qué salió bien, qué mejorar y acciones;
5. marca **indicios de texto generado con IA**: rasgos de estilo (rayas largas, muletillas, vocabulario
   genérico, emojis como viñetas, negritas en cada viñeta) y, con la capa de IA, el juicio de DeepSeek con
   alias en lugar de nombres. El juicio se guarda por texto en `fis.ia_textos` para no repetir llamadas.

La verificación «Ceremonias ágiles» de la rúbrica usa este análisis (cumplimiento y calidad). Todo queda en
`fis.agil_resumen`, `fis.agil_sprints` y `fis.agil_registros`, y se ve en la pestaña **Ágil** del portal.

## Portal del profesor (aplicación web sobre PostgreSQL)

`reviewer/portal.py` es una aplicación Flask (gunicorn) que arma cada página en el momento con los
datos vivos de la base (`reviewer/sitio.py` dibuja las páginas, `reviewer/marca.py` tiene la
identidad Javeriana/FIS). nginx (`deploy/nginx.conf`) es la única entrada: reenvía al portal y
publica Metabase en `/metabase/` solo para quien tiene sesión en el portal.

```
navegador ─▶ nginx «sitio» ─┬─▶ portal (Flask) ──▶ PostgreSQL: fis.* (revisiones) y portal.* (usuarios, config, cola)
                            └─▶ /metabase/ (auth_request al portal) ─▶ Metabase (tableros incrustados)
revisor (trabajador) ◀── portal.solicitudes ── el profesor pide una revisión desde el portal
```

Todo queda en el esquema `portal` (Metabase no lo ve: su usuario de lectura solo tiene el esquema `fis`):

| Tabla | Qué guarda |
|---|---|
| `portal.usuarios` | cuentas (PBKDF2), rol `admin` o `colega`, activo, último ingreso |
| `portal.auditoria` | ingresos, ingresos fallidos, salidas, solicitudes de revisión, cambios de configuración y de usuarios |
| `portal.config` / `portal.config_historial` | configuración del curso y rúbricas vigentes, y cada versión anterior con autor y fecha |
| `portal.solicitudes` | cada revisión pedida (o programada): alcance, rúbrica, IA, estado, duración y registro completo |

Páginas: **Panorama**, **Revisiones** (pedir una revisión de todos o de un equipo, estado de cada
repo frente a su último push en GitHub, historial y registro en vivo, cancelar), **Rúbricas** (las
de cada entrega con criterios, pesos, niveles y qué verifica el agente; los administradores las
editan), **Tableros** (Metabase incrustado con *static embedding* firmado), **Estudiantes**,
**Uso de IA**, **El agente**, **Administración** (curso, fechas de corte, equipos incluidos, cuentas que
no son estudiantes, revisión programada, usuarios y auditoría) y **Mi cuenta**.

La sesión es una cookie firmada (HttpOnly, SameSite=Lax, Secure detrás de HTTPS) que se valida contra
la base en cada petición: desactivar un usuario o cambiarle la contraseña cierra sus sesiones.
Los formularios llevan token CSRF; tras 5 intentos fallidos en 5 minutos la cuenta espera.

### Períodos, grupos y estudiantes (`reviewer/grupos.py`)

| Tabla | Qué guarda |
|---|---|
| `sim.equipos` | grupos por período y clase: código, nombre, repo, sistema asignado y si está activo |
| `sim.integrantes` | estudiante, grupo, cuenta de GitHub y rol; la base impide estar en dos grupos del mismo período |
| `portal.config` → `periodo:<código>` | configuración y rúbricas con que cerró cada período |

Hay tres roles: `admin`, `colega` y `estudiante`. Para `estudiante` todo está cerrado salvo lo que figure en
`PAGINAS_ESTUDIANTE` (`portal.py`), así que una página nueva nace cerrada. Su equipo se toma de la cuenta, nunca
de la dirección. `/_sesion`, con la que nginx abre Metabase y SonarQube, responde 403 a los estudiantes.

Las páginas del profesor muestran un período a la vez, según el prefijo de los repos. Los anteriores se abren
desde **Grupos**, solo para consulta. Los tableros de Metabase no filtran por período: se elige el equipo.

### Caso del simulador (`reviewer/caso.py` y `reviewer/paginas_caso.py`)

`sim.casos` guarda cada versión del caso completa, en JSON: clientes, sistemas y hechos. `caso.py` tiene el
formato y dos revisiones: `leer` rechaza un archivo que no se puede interpretar y `validar` dice qué le falta a
un borrador para publicarse. Solo se editan borradores, y cada período tiene a lo sumo un caso publicado
(lo garantiza la base). `sim.equipos.sistema` guarda el identificador del sistema asignado.

El caso contiene las soluciones. A los estudiantes solo llegan `presentacion` y la `descripcion` de su sistema,
y una prueba comprueba que ningún hecho aparezca en su página. El caso real no se versiona, porque este
repositorio es público: `config/caso_ejemplo.yaml` es un ejemplo de otro tema que documenta el formato.

### Entrevistas (`reviewer/entrevista.py` y `reviewer/paginas_entrevista.py`)

| Tabla | Contenido |
|---|---|
| `sim.citas` | equipo, cliente, módulo, horas, objetivo y preguntas; `cierre` es el fin real |
| `sim.asistencias` | quién entró a cada cita |
| `sim.mensajes` | la conversación, con quién preguntó, el tipo de pregunta y si tuvo respuesta |
| `sim.hechos_obtenidos` | qué hecho se mencionó u obtuvo, y con cuál pregunta |

Cada pregunta hace dos llamadas a DeepSeek. El **selector** recibe los temas de ese cliente y devuelve
identificadores; el servidor descarta los que no le corresponden y admite dos por turno. El **cliente** recibe su
personaje, los nombres que el equipo ha dicho, la conversación y solo lo que se desbloqueó. El requisito de referencia no se envía en ninguna de las dos.

- La hora la da la base. Las reservas pasan de a una por un bloqueo, y un índice único impide repetir la hora.
- Se atiende una pregunta por equipo a la vez, sin mantener abierta la transacción mientras responde DeepSeek.
- Si DeepSeek falla, la pregunta queda marcada, el cierre se corre (hasta 15 minutos) y una cita sin ninguna
  respuesta no gasta cupo.
- El saludo lo escribe el servidor (`entrevista.saludo`): según la hora, el campo `saludo` del cliente y si ya se conocen.
  El cliente cuenta su problema (`apertura`) cuando el equipo se presenta.
- Los nombres de los estudiantes, también el de pila, se cambian por alias antes de salir hacia DeepSeek y se restituyen
  en la respuesta. El cliente solo sabe el alias de quien dijo su nombre.
- La sala no usa JavaScript: la conversación va en un marco que se recarga cada 4 segundos.
- El contenedor `portal` recibe por esto la clave de DeepSeek, y gunicorn usa hilos.
- Las reglas (`simulador` en la configuración del curso) se editan en la página «Entrevistas».

### Actas y comprensión (`reviewer/comprension.py` y `reviewer/paginas_acta.py`)

`sim.actas` guarda cada versión del acta y su comparación; `sim.historias`, la de cada historia de GitHub.

- El equipo escribe el acta cuando termina la cita. Un borrador guardado sobre una versión vieja se rechaza sin perder
  lo escrito. Corregir un acta entregada crea otra versión, dentro del plazo (`horas_acta`) o si el profesor lo permite.
- El trabajador compara las actas entregadas, hasta tres intentos. El profesor puede hacerlo antes desde el acta.
- A DeepSeek se envían los requisitos del equipo, lo que dijo el cliente y los hechos del sistema **con su requisito de
  referencia**. Es el único punto donde la referencia sale del servidor; el resultado solo lo ve el personal del curso.
- «Respaldado» exige una frase del cliente que esté en la transcripción. Si no está, queda «por verificar».
- Lo que corrige el profesor se conserva al volver a comparar.
- Las historias se leen de GitHub cuando el profesor lo pide, y solo se comparan las nuevas o cambiadas.

### Pruebas del agente (`reviewer/paginas_pruebas.py` y `deploy/pruebas/`)

La página «Pruebas» (administradores) llama al mismo `entrevista.responder` que las entrevistas y guarda en
`sim.pruebas_turnos` lo que se envió, lo que se recibió y el tiempo. `deploy/pruebas/` levanta una copia separada con
datos inventados y su propia base, solo en `127.0.0.1`.

### Revisiones bajo demanda (`reviewer/trabajador.py`)

El contenedor `revisor` es un trabajador que toma las solicitudes de `portal.solicitudes` en orden,
ejecuta `revisar` o `revisar-todos` y guarda la salida en la base cada 2 segundos (el portal la
muestra en vivo). Revisa la marca de cancelación con la misma frecuencia. Si la revisión programada
está activa, encola una revisión de todos los equipos cada `intervalo_horas`. Sin revisiones en cola, compara las
actas pendientes. Una solicitud que
quedó a medias por un reinicio se marca como interrumpida.

## Cómo se verifica el uso de IA (`checks.evidencias_ia` y `reviewer/ia.py`)

- **Evidencia directa**: firmas de asistentes en commits, PR o issues (`Co-authored-by: Copilot/Claude`,
  «Generated with…»); commits, PR o revisiones hechos por cuentas de agentes de IA (Copilot coding agent,
  Devin, Claude, Jules…); ramas creadas por agentes (`copilot/…`, `claude/…`); archivos de configuración
  de asistentes en el repo (`CLAUDE.md`, `AGENTS.md`, `.cursorrules`, `copilot-instructions.md`…).
- **Señal indirecta**: commits con bloques grandes de código (2.400+ líneas de una vez, o 500+ líneas a
  menos de 15 minutos del commit anterior). Se abre cada commit marcado y se descartan los archivos
  generados (lockfiles, compilados, imágenes, datos); si lo escrito no llega a 400 líneas, la señal se elimina.
- **Familias** (`checks.CRITERIOS_IA`, explicadas criterio por criterio en la pestaña Uso de IA):
  evidencia directa; subida masiva (código en bloque y, desde esta versión, commits con 40+ archivos, que
  `ia.refinar` reduce a los archivos escritos a mano); estilo de los textos (mensajes de commit con cuerpo de
  viñetas, etiquetas en negrita o frases de plantilla; descripciones de PR e historias con rasgos de texto
  generado; ceremonias ágiles); y ritmo de trabajo (última hora, commits muy grandes).
- **Límite**: ninguna revisión del repositorio puede asegurar que *no* se usó IA, porque copiar código
  desde un chat no deja rastro. Las señales sirven para decidir qué preguntar en la sustentación.

## Modo de esta cohorte: solo evaluar

El despliegue del servidor **solo lee** de GitHub: el trabajador no publica comentarios ni
crea issues en los repos de los equipos, y nada de `plantilla-equipo/` se ha copiado a
`Repository_Template_FIS`. Lo único que el agente escribió en GitHub fue una issue de prueba en
este mismo repositorio (`fis_edu_reviewer#1`).

Para la próxima cohorte quedan listos, sin activar:

- `--publicar` y el workflow `revision.yml` con `FIS_PUBLICAR=true`: retroalimentación semanal
  a cada equipo en una issue de bitácora, sin notas.
- `plantilla-equipo/`: guardas de PR, plantillas de historia de usuario y tarea, plantilla de
  PR y `CONTRIBUTING.md` con la política de uso de IA.

## Seguridad y privacidad

- Contraseñas aleatorias generadas por `deploy/instalar.sh` en `deploy/.env` (permiso 600,
  ignorado por git). El token de GitHub y la clave de DeepSeek viven solo ahí.
- PostgreSQL, MongoDB y (en instalaciones nuevas) Metabase escuchan solo en `127.0.0.1` del servidor;
  únicamente nginx se publica, pensado para quedar detrás de un proxy reverso HTTPS.
- El portal exige sesión en todas las páginas y en `/metabase/`; contraseñas con PBKDF2 (600.000 iteraciones), CSRF en los
  formularios, límite de intentos por usuario y por dirección, y auditoría de cada acción, también de los accesos
  denegados a estudiantes.
- El ingreso pide un captcha de imagen generado en el propio portal (`reviewer/captcha.py`), sin servicios externos.
  Cada imagen sirve una vez y vence a los 10 minutos.
- El contenedor del portal corre sin root, sin capacidades y con el sistema de archivos de solo lectura.
- Las pre-notas no se imprimen en los registros ni se suben a este repositorio, que es público.
- A DeepSeek se le envían alias en lugar de usuarios, nombres y correos de los estudiantes.
- El contenido de los repos se trata como dato: si alguien escribe instrucciones dirigidas al
  revisor, se reporta como señal y no se obedece. Los enlaces simbólicos de los repos no se siguen.
- Los clientes simulados reciben solo los hechos que la pregunta desbloqueó: lo demás no está en su contexto y no se
  puede sacar con trucos. Las órdenes dirigidas al agente no desbloquean nada y quedan marcadas para el profesor. Si una
  respuesta recita instrucciones o identificadores, se reemplaza.
- `tests/test_seguridad.py` cubre estas reglas y recorre todas las rutas: una página nueva sin protección hace fallar
  la prueba. La guía es OWASP Top 10 y OWASP Top 10 para aplicaciones con LLM.

## Operación

| Tarea | Comando (desde la raíz del repo, en el servidor) |
|---|---|
| Instalar o actualizar | `sh deploy/instalar.sh` |
| Ver estado y conteos | `sh deploy/estado.sh` |
| Pedir una revisión | Portal → **Revisiones** (o un equipo → «Revisar este equipo ahora») |
| Crear un usuario | Portal → **Administración** (o `docker compose -f deploy/docker-compose.yml exec revisor python -m reviewer usuario agregar <usuario> [--admin]`) |
| Revisar las tres entregas | `docker compose -f deploy/docker-compose.yml exec revisor python -m reviewer revisar-todos --entrega todas --ia --salida /datos/manual` |
| Ver registros | `docker compose -f deploy/docker-compose.yml logs -f revisor` |
| Respaldar PostgreSQL | `docker compose -f deploy/docker-compose.yml exec postgres pg_dump -U fis fis > fis.sql` |
| Apagar | `docker compose -f deploy/docker-compose.yml down` (los datos quedan en los volúmenes) |

Cambio de período: en FIS, portal → **Grupos → Abrir un período nuevo**; en las demás asignaturas, **Administración**
(asignatura elegida arriba) → período, prefijo, fechas y cuentas excluidas. **Rúbricas** → período y alcance de cada
entrega. Una asignatura nueva se crea en **Administración → Nueva asignatura**. Los YAML de `config/` solo se usan para
sembrar una base vacía. Los grupos, el caso y las entrevistas con clientes simulados pertenecen a FIS.

## Límites conocidos

- Las fechas de corte salen de la programación académica de la universidad: hay que actualizarlas en
  el portal al abrir cada período.
- Los tableros Projects solo se leen si el token tiene **Projects: lectura** a nivel de organización.
- La cobertura solo se lee si el proyecto está en SonarCloud y es público.
- Diagramas y patrones se detectan por nombres y menciones; su calidad la juzga la IA y la
  confirma el profesor.
- Los puntajes son sugerencias: la nota y el factor individual los decide el profesor tras la
  sustentación.
- El tablero Kanban (Projects) solo guarda su estado actual: en revisiones de entregas pasadas,
  la columna de cada tarjeta se compara con el estado de hoy de la issue, no con el de la fecha de corte.

## Calibración contra las notas del profesor (período 2630)

Comparando las pre-notas del agente con las notas que el profesor puso en las entregas 1 y 2, el
agente resulta más severo, sobre todo en estos puntos (pendientes para la próxima cohorte):

- **Trazabilidad issue – commit**: solo cuenta un commit como ligado si su mensaje dice `#n`. Los
  equipos enlazan mucho trabajo a través del PR (`Closes #n`) o del nombre de la rama; habría que
  contar los commits de un PR que cierra la issue (consulta GraphQL de commits por PR).
- **Historias de usuario**: busca criterios de aceptación y DoD dentro del cuerpo de cada issue. Varios
  equipos definen el DoD una sola vez en la Wiki o en una plantilla; debería aceptarse ese DoD común.
- **GitFlow**: exige feature → `develop` y solo release/hotfix → `main`. Si el curso acepta otro flujo
  (por ejemplo feature → main con revisión), hay que ajustar la verificación a lo que se enseñó.
