# Recorrido por el portal

Capturas del portal publicado en <https://fis-review.puj-nlp.co/>, tomadas el 24/11/2026 con los
datos del período 2630 (entrega final).

> **Datos anonimizados.** Este repositorio es público, así que antes de cada captura se cambiaron
> en el navegador los usuarios de GitHub por `estudiante01`…`estudiante20`, los repos por
> `FIS_XXXX_G1`…`G4`, los nombres de los proyectos por «ProyectoA/B», los SHA de los commits por
> valores ficticios y las cuentas de monitores por `monitor1/2`. El detalle de las señales de IA
> (archivos y commits) aparece difuminado. Las cifras (pre-notas, commits, porcentajes) son las
> reales de ese día.

Para qué sirve cada página y cómo leer la pre-nota, el uso de IA y el factor individual:
[GUIA_PROFESOR.md](GUIA_PROFESOR.md).

## Ingreso

Solo entran profesores y monitores con usuario y contraseña. Los usuarios se crean en
**Administración**.

![Página de ingreso](img/01-ingreso.jpg)

## Panorama

La vista inicial: indicadores del curso, pre-nota por equipo, evolución de la pre-nota entre
revisiones y, más abajo, el mapa de criterios, las tarjetas de cada equipo y los hallazgos
principales.

![Panorama del curso](img/02-panorama.jpg)

## Equipos

Todos los equipos en una tabla: pre-nota, cumplimiento ágil, Sonar interno y del equipo, uso de IA,
commits y última revisión.

![Comparación de equipos](img/03-equipos.jpg)

Dentro de un equipo, la barra superior cambia de equipo sin perder la vista. Arriba están los
indicadores y el resumen ágil; después, el reparto de commits y la actividad por semana.

![Detalle de un equipo](img/04-equipo.jpg)

Integrantes con su factor sugerido y la calidad del código según Sonar:

![Integrantes y Sonar del equipo](img/05-equipo-integrantes.jpg)

Por cada entrega, el puntaje sugerido por criterio con su tipo (auto, asistido o humano), su nivel y
la justificación:

![Criterios de la entrega final con su justificación](img/06-equipo-rubrica.jpg)

## Ágil

Cumplimiento de sprints y ceremonias por equipo y la columna «Qué revisar» con las alertas:

![Comparación ágil de los equipos](img/07-agil.jpg)

En cada equipo: los sprints con su planning, dailies, review y retro, y los registros con fuerte
indicio de texto generado con IA.

![Sprints y ceremonias de un equipo](img/08-agil-equipo.jpg)

## Sonar

Análisis interno con el mismo perfil de reglas para todos los equipos, frente al Sonar que cada
equipo tiene en su pipeline:

![Comparación de Sonar](img/09-sonar.jpg)

## Estudiantes

Listado con commits, semanas activas, issues cerradas, factor sugerido y uso de IA:

![Listado de estudiantes](img/10-estudiantes.jpg)

Página de un estudiante para preparar la sustentación: indicadores, actividad por semana, uso de IA
y señales de proceso (difuminados aquí). Más abajo están el récord por entrega y los últimos
commits.

![Detalle de un estudiante](img/11-estudiante.jpg)

Preguntas de sustentación por entrega, escritas sobre los propios commits del estudiante:

![Preguntas para la sustentación](img/12-estudiante-preguntas.jpg)

## Uso de IA

Qué se verifica, sus límites y el resultado estudiante por estudiante:

![Uso de inteligencia artificial](img/13-uso-ia.jpg)

## Revisiones

Revisiones bajo demanda: se elige qué revisar, la rúbrica, si se usa IA y si se corre el Sonar
interno. Debajo se compara el último push de cada equipo con su última revisión.

![Revisiones bajo demanda](img/14-revisiones.jpg)

## Rúbricas

Criterios, pesos, niveles y qué verifica el agente en cada entrega. Los administradores las editan.

![Rúbrica de la entrega final](img/15-rubricas.jpg)

## El agente

Página para presentar el agente a colegas: cómo trabaja y qué revisa.

![Presentación del agente](img/16-agente.jpg)

## Administración

Curso y período, fechas de corte, equipos que se revisan, cuentas que no son estudiantes y revisión
programada. Más abajo están los usuarios y la auditoría de ingresos, solicitudes y cambios (no se
muestran aquí).

![Administración del agente](img/17-administracion.jpg)

## Tableros

La pestaña **Tableros** incrusta los dos tableros de Metabase (**Resumen del curso** y **Detalle por
proyecto**). No tiene captura: el tablero incrustado no cargó cuando se tomaron estas imágenes y,
además, sus datos no se pueden anonimizar desde el navegador.
