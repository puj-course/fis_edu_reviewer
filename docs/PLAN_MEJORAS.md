# Plan de mejoras: varias asignaturas, rúbricas por período, reportes y claridad del uso de IA

Este plan recoge la revisión del portal hecha sobre el despliegue del período 2630 y lo que se
implementa en esta versión. Cada punto dice el problema, la decisión y cómo se verifica.

## 1. Problemas encontrados en el despliegue actual

| # | Problema | Causa | Arreglo |
|---|---|---|---|
| 1.1 | El tablero **«Resumen del curso»** (la primera pestaña de Tableros) no carga completo al abrirlo | Las vistas `fis.v_aporte`, `fis.v_senales` y `fis.v_preguntas` no tienen la columna `entrega_nombre`, pero el filtro «Entrega» de Metabase la usa: la tarjeta de aporte responde con error (`column "entrega_nombre" does not exist`, visto en los registros de Metabase) | Las vistas exponen `entrega_nombre` y `asignatura`; el tablero agrega el filtro de asignatura |
| 1.2 | El portal pide `favicon.ico` en cada página y, sin sesión, lo redirige al ingreso (35 redirecciones en una semana) | No hay ícono declarado | Ícono propio en línea (SVG) y ruta `/favicon.ico` pública |
| 1.3 | Toda la configuración asume una sola asignatura (FIS) | `portal.config` guarda una sola clave `curso` | Asignaturas como entidad propia (punto 2) |
| 1.4 | No se pueden agregar ni quitar entregas desde el portal | La configuración avanzada lo prohíbe porque cada entrega necesita su rúbrica | Formulario para agregar una entrega con su rúbrica base y para quitarla |
| 1.6 | **Los cambios hechos en el portal (fechas, rúbricas, equipos) se perdían al recargar** | La conexión del portal devuelve filas como diccionarios y `cargar_con` las leía como tuplas: nunca encontraba la clave `curso` y volvía a sembrar desde los YAML en cada página (456 re-siembras en el historial de producción) | Lectura con filas tipo tupla explícitas; prueba de persistencia en la base de prueba |
| 1.5 | La barra de navegación tiene 11 pestañas sin agrupar y en el celular se corta | Diseño inicial | Navegación agrupada (Análisis · Reportes · Operación), selector de asignatura y ajuste a pantallas pequeñas |

## 2. Varias asignaturas

**Decisión.** Cada asignatura es una configuración completa e independiente: organización de GitHub,
prefijo de los repos de sus equipos, período, entregas con fecha de corte, rúbricas, cuentas que no son
estudiantes y revisión programada. Ejemplo: *Fundamentos de Ingeniería de Software* (`FIS_2630_…`) y
*Bases de Datos* (`BD_2630_…`).

- **Configuración** (`reviewer/configuracion.py`): claves `asignaturas` (la lista), `curso:<id>` y
  `rubrica:<id>:<entrega>` en `portal.config`. La primera vez que corre la versión nueva, la
  configuración que ya existe se copia como asignatura `fis` sin perder su historial, y se siembran
  las asignaturas de `config/*.yaml` (FIS y Bases de Datos).
- **Datos** (`fis.revisiones.asignatura`, `portal.solicitudes.asignatura`): cada revisión y cada
  solicitud sabe a qué asignatura pertenece. Las revisiones anteriores quedan en `fis`.
- **Portal**: selector de asignatura en la barra superior; todas las páginas (Panorama, Equipos, Ágil,
  Sonar, Estudiantes, Uso de IA, Reportes, Revisiones, Rúbricas) muestran solo la asignatura elegida.
  Los administradores crean asignaturas desde **Administración**.
- **Agente**: `python -m reviewer revisar-todos --asignatura bd`; el trabajador programa la revisión
  automática de cada asignatura con su propio intervalo.
- **Verificaciones para Bases de Datos**: `modelo_datos` (modelo entidad-relación o relacional y su
  documentación), `scripts_sql` (DDL con llaves primarias y foráneas, restricciones e índices; datos de
  prueba), `consultas_sql` (consultas con JOIN, agregaciones, subconsultas, vistas, procedimientos,
  funciones y triggers) y `migraciones` (versionamiento del esquema). Se suman a las 29 existentes.

## 3. Rúbricas que dicen cuándo y qué se evalúa

Cada rúbrica tiene ahora una sección `evaluacion`:

```yaml
evaluacion:
  desde: corte_anterior      # inicio del período: una fecha, corte_anterior o nada (toda la historia)
  ramas: [main, develop]     # ramas cuyos commits se revisan (opcional)
  rutas: [src, db, docs]     # carpetas donde se busca el código y los scripts (opcional)
  que_se_evalua:             # lo que el profesor quiere que se mire en el repo, en palabras simples
    - Modelo entidad-relación y modelo relacional en docs/
    - Scripts DDL en db/ con llaves y restricciones
```

- **Período**: la revisión mira la actividad (commits, PR, issues) **entre `desde` y la fecha de
  corte**. El estado de los archivos se toma en la fecha de corte, como antes. `corte_anterior` empieza la
  ventana el día siguiente al corte de la entrega anterior; sin `desde` se mira toda la historia (el
  comportamiento de la versión anterior, para no cambiar las pre-notas ya calculadas).
- **Qué se evalúa**: se muestra en la página de la rúbrica, en el reporte de cada equipo y en el informe
  formativo; `ramas` y `rutas` cambian lo que el agente recolecta y verifica.
- El profesor edita período y alcance con un formulario en la página de la rúbrica (o en YAML).

## 4. Reportes consolidados (página y PDF)

Nueva pestaña **Reportes**, con dos audiencias:

| Reporte | Profesor | Estudiantes |
|---|---|---|
| Curso (todos los equipos) | Pre-nota por equipo y criterio, alertas, uso de IA, aporte | — |
| Equipo | Rúbrica completa con justificación, indicadores, integrantes con factor sugerido, señales, uso de IA, preguntas de sustentación | Nivel alcanzado por criterio, qué se cumple y qué falta, preguntas guía para mejorar y el aporte de cada integrante; sin factor individual ni preguntas de sustentación |
| Estudiante | Récord por entrega, factor sugerido, uso de IA, señales y preguntas de sustentación | Su actividad, regularidad, lo que se ve de su trabajo y qué mejorar |

Cada reporte se ve como página y se descarga en PDF (`reportlab`, sin dependencias del sistema). La
versión para estudiantes sirve para enviarla al equipo; la pre-nota aparece marcada como sugerida y
sujeta a la sustentación.

## 5. Claridad en la evaluación del uso de IA

La pestaña **Uso de IA** explica primero **qué se busca y por qué**, con una tabla de criterios
(qué es, cómo se mide, umbral y qué significa) agrupados en cuatro familias:

1. **Evidencia directa** (huella explícita de una herramienta): firmas en commits, cuentas y ramas de
   agentes, archivos de configuración de asistentes, PR o issues que declaran contenido generado.
2. **Subida masiva** (código que llega en bloque): commits de cientos o miles de líneas escritas de una
   vez o a minutos del anterior, y commits que suben decenas de archivos nuevos de golpe, sin contar
   archivos generados. **Nuevo**: subida masiva de archivos.
3. **Estilo de los textos** (cómo está escrito): rasgos típicos de texto generado en ceremonias, PR,
   historias de usuario y mensajes de commit (rayas largas, muletillas, vocabulario genérico, emojis como
   viñetas, cuerpos largos con viñetas en negrita). **Nuevo**: estilo en mensajes de commit y en
   descripciones de PR e historias.
4. **Ritmo de trabajo** (proceso): trabajo concentrado en las horas previas al corte y ráfagas de commits.

Cada estudiante muestra cuántos hallazgos tiene por familia. Se mantiene el principio: nada de esto
prueba uso de IA ni lo descarta; dice qué preguntar en la sustentación.

**Criterios adicionales que se proponen para una siguiente versión** (no automatizados aún): archivos que
aparecen completos y nunca se modifican después, diferencias fuertes de estilo de código entre
integrantes o entre entregas del mismo estudiante, comentarios de código excesivamente explicativos y
uniformes, y la comparación con lo que el estudiante explica en la sustentación (registro manual del
profesor).

## 6. Pruebas

- Unitarias (`pytest`): migración de configuración a varias asignaturas, validación de la sección
  `evaluacion`, ventana de evaluación sobre la evidencia, nuevas verificaciones de Bases de Datos, nuevos
  criterios de IA, generación de PDF de equipo, estudiante y curso, y rutas del portal con una base de
  datos de prueba.
- Manual en navegador sobre una copia de los datos en una base de prueba: navegación, selector de
  asignatura, reportes y descarga de PDF en escritorio y en celular.

## 7. Despliegue

1. `git pull` en el servidor y `sh deploy/instalar.sh` (reconstruye portal y revisor, aplica el esquema,
   actualiza los tableros de Metabase).
2. Verificar `/salud`, ingresar al portal, revisar Panorama, Reportes y el tablero «Resumen del curso».
3. Crear en GitHub los repos de Bases de Datos con el prefijo configurado y pedir la primera revisión
   desde **Revisiones** con la asignatura «Bases de Datos» seleccionada.
