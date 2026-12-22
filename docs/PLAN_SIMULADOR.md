# Plan: simulador de clientes y Product Owner

Estado: la fase 1 (períodos, grupos y acceso) está construida. Las demás son una propuesta.

Este repositorio es público. Por eso el plan no incluye reglas ni soluciones del caso: ese material se
carga en la base de datos desde el portal y nunca se versiona aquí.

## 1. Qué se quiere lograr

Que los estudiantes practiquen la ingeniería de requisitos con clientes que se comportan como clientes:
hay que pedirles cita, prepararse, preguntar bien y contrastar lo que dicen. Y que el profesor pueda ver,
por equipo y por semana, tres cosas:

1. si hicieron las entrevistas y qué tan bien preguntaron;
2. si entendieron los requerimientos, funcionales y no funcionales;
3. si el trabajo en Scrum avanza según lo previsto.

La tercera ya existe en parte (pestaña **Ágil**: sprints, ceremonias y calidad de los registros). Lo nuevo
es unirla con las dos primeras.

Todo es configurable por semestre: período, equipos, caso, clientes, horarios, plan semanal y fechas.

## 2. Recorrido completo

```
Profesor: crea el período ─▶ registra equipos ─▶ carga y publica el caso ─▶ define el plan semanal
                                                                               │
Equipo:   pide cita (objetivo + preguntas) ─▶ entrevista de 1 hora ─▶ escribe el acta ─▶ historias en GitHub
                                                      │                    │                   │
Sistema:                                     hechos obtenidos ──▶ hechos en el acta ──▶ hechos en el backlog
                                                      └────────────────────┴───────────────────┘
                                                                           │
Product Owner: revisión semanal contra el plan ─▶ retroalimentación al equipo y semáforo al profesor
```

## 3. Decisiones de diseño

### 3.1 El caso se escribe como «hechos», no como un texto largo

Cada cosa que un equipo debería descubrir es un hecho con dueño y condición. Ejemplo de otro dominio
(alimentación escolar), para no revelar nada del caso real:

```yaml
- id: S1-RNF-02
  sistema: S1
  modulo: "05"
  tipo: no_funcional          # funcional | regla | excepcion | permiso | no_funcional
  calidad: disponibilidad     # solo en los no funcionales, según ISO/IEC 25010
  cliente: rectora
  se_revela_si: "preguntan qué pasa cuando no hay internet en la sede"
  lo_que_dice: "En la vereda se va la señal toda la mañana y los niños igual almuerzan."
  referencia: "Registrar entregas sin conexión y sincronizar en menos de 24 h sin duplicar"
  importancia: esencial       # esencial | deseable
```

El cliente cuenta la molestia con sus palabras (`lo_que_dice`). Convertirla en un requisito medible
(`referencia`) es trabajo del equipo, y es lo que se compara después.

### 3.2 El cliente no puede filtrar lo que no sabe

Pedirle a un modelo que «no revele» algo que tiene en su contexto no es confiable. Por eso cada turno
tiene dos pasos:

1. **Selector**: recibe la pregunta y la lista de hechos de ese cliente. Devuelve solo identificadores.
   El servidor comprueba que sean de ese cliente y de ese sistema.
2. **Cliente**: recibe su personalidad, la conversación y únicamente los hechos ya desbloqueados.

Consecuencias: la solución de referencia nunca llega al modelo que conversa, un truco del tipo «ignora tus
instrucciones» no tiene qué extraer, y queda registrado qué pregunta desbloqueó cada hecho. Si preguntan
algo que el caso no define, el cliente dice que no lo sabe y queda como pregunta pendiente, en lugar de
inventar una regla distinta para cada equipo.

### 3.3 El acta la escribe el equipo

El sistema guarda la transcripción, pero no genera el acta. El equipo la escribe en un plazo configurable
(48 h propuesto). Si la generara el sistema, se perdería el ejercicio y también la evidencia de comprensión.

### 3.4 El Product Owner acompaña, no califica

- **Reunión con el equipo**: conversación con agenda propia para priorizar, validar alcance y aceptar o
  devolver historias.
- **Revisión semanal automática**: compara el plan de la semana con las entrevistas, el acta, las issues,
  el tablero y las ceremonias. Al equipo le hace preguntas y le señala riesgos («no han hablado con
  operaciones sobre excepciones»), nunca le entrega el hecho que falta. Al profesor le da un semáforo con
  la evidencia.

Durante las primeras tres semanas la retroalimentación queda en borrador hasta que el profesor la apruebe.
Después puede salir sola, si así se configura. La nota siempre es del profesor.

## 4. Qué verá el profesor

- **Matriz de requerimientos** por equipo: cada hecho en uno de cuatro estados (no preguntado, obtenido en
  entrevista, registrado en el acta, convertido en historia). Es la respuesta directa a «¿entendieron?».
- **Hechos inventados**: lo que aparece en el acta o el backlog y ningún cliente dijo.
- **Funcionales y no funcionales** por separado, y cuántos de los no funcionales tienen una medida.
- **Entrevistas**: citas cumplidas y perdidas, transcripción completa, calidad de las preguntas (abiertas,
  de seguimiento, sobre excepciones, sobre calidad) y quién participó.
- **Semana a semana**: lo previsto frente a lo observado y el dictamen del Product Owner.
- **Comparación entre equipos** con porcentajes, porque cada sistema tiene hechos distintos.

## 5. Cambios en la aplicación

### Datos (esquema nuevo `sim` en el mismo PostgreSQL)

| Tabla | Contenido |
|---|---|
| `sim.casos` | caso, versión, estado (borrador o publicado) y contenido |
| `sim.equipos` | período, clase, código, repo de GitHub y sistema asignado |
| `sim.integrantes` | equipo, usuario del portal, usuario de GitHub y rol en Scrum |
| `sim.citas` | equipo, cliente, inicio, fin, objetivo, preguntas preparadas y estado |
| `sim.mensajes` | cita, autor, texto y hora |
| `sim.hechos_obtenidos` | equipo, hecho, cita y mensaje que lo desbloqueó |
| `sim.actas` | cita, versión, contenido y fecha de entrega |
| `sim.plan_semanal` | período, sistema, semana e hitos esperados |
| `sim.seguimientos` | equipo, semana, dictamen, borrador o publicado y quién aprobó |

Las tablas `fis.*` se distinguen por repo y el nombre del repo incluye el período, así que el historial de
semestres anteriores se conserva. Un caso publicado no se edita: se crea otra versión, para que todos los
equipos de un semestre trabajen con la misma.

### Lo que hay que cambiar en lo existente

| Hoy | Cambio necesario |
|---|---|
| Cualquier cuenta con sesión ve todo el portal, incluidas las pre-notas | Rol `estudiante` con acceso denegado por defecto y solo a las páginas de su equipo |
| `/_sesion` responde «sí» a cualquier sesión, y nginx la usa para abrir `/metabase/` y `/sonar/` | Responder «sí» solo a `admin` y `colega`. **Debe hacerse antes de crear la primera cuenta de estudiante** |
| `gunicorn -w 3` síncrono con tiempo límite de 60 s | Trabajadores con hilos: tres respuestas lentas del modelo bloquearían todo el portal |
| La política de contenido no permite ningún script | Permitir un único archivo propio para la conversación en vivo |
| `llm.py` tiene un solo papel fijo (revisor) y solo devuelve JSON | Papel por parámetro y un método de conversación |
| Los equipos se descubren por prefijo de repo | Registro explícito de equipos; el prefijo queda como verificación |
| El período es un solo campo de texto | Asistente «Nuevo período»: copia configuración, rúbricas y plan del anterior y pide lo que cambia |

### Privacidad

- Las conversaciones se envían al proveedor de IA con alias, igual que hoy las revisiones.
- Los estudiantes deben saber, antes de la primera cita, que se guarda la transcripción, quién la ve y por
  cuánto tiempo.
- Un equipo nunca ve citas, actas ni resultados de otro.

## 6. Agenda

- Citas de 60 minutos, con duración configurable por cliente.
- Un equipo por cliente en cada franja. La base de datos impide la doble reserva.
- Para confirmar hay que escribir el objetivo y al menos cinco preguntas.
- El reloj lo controla el servidor: la sala abre a la hora, avisa a los 5 minutos del final y se cierra.
- Cancelar o mover, hasta 12 h antes. No asistir queda registrado.
- Tope de citas por equipo y cliente (dos propuesto). El profesor puede conceder otra.
- El profesor puede entrar a cualquier entrevista en curso como observador.

Con citas de una hora y cinco equipos, cada cliente necesita al menos cinco horas de atención por semana.

## 7. Plan semanal de referencia

Las semanas son provisionales: se ajustan con el calendario académico del período.

| Semana | Lo que debe hacer el equipo | Lo que revisa el Product Owner |
|---|---|---|
| 1 | Roles de Scrum, repositorio, tablero, lectura del caso | Equipo y herramientas listos |
| 2 | Citas pedidas y preguntas preparadas; primeras 2 entrevistas | Calidad de la preparación |
| 3 | Las 3 entrevistas restantes; actas | Los cinco clientes consultados |
| 4 | Módulos elegidos, requisitos funcionales y no funcionales, matriz de permisos | Contradicciones detectadas entre clientes |
| 5 | Segunda ronda para dudas; historias con criterios de aceptación | Historias con fuente y prioridad |
| 6 | **Entrega 1** | Recorrido entrevista → acta → historia |
| 7 a 9 | Arquitectura, modelo de datos y módulos fijos | Un incremento demostrable por semana |
| 10 | Un cliente cambia una necesidad | Cómo replanifican |
| 11 y 12 | Patrones, diagramas y **Entrega 2** | Tres módulos fijos desde dos perfiles |
| 13 a 15 | Módulos elegidos, pruebas, despliegue | Aceptación de historias terminadas |
| 16 | **Entrega 3** y cierre | Aceptadas, devueltas y pendientes |

El cambio de la semana 10 es opcional y configurable. Sirve para evaluar replanificación, que la rúbrica
de la entrega 1 ya menciona y hoy es difícil de observar.

## 8. Fases de construcción

| Fase | Incluye | Está lista cuando |
|---|---|---|
| **0. Caso** | Corregir y completar el caso: hechos, no funcionales, quinto sistema, versión para estudiantes | El validador no reporta errores y el profesor aprueba el contenido |
| **1. Períodos, equipos y acceso** | Asistente de período, registro de equipos e integrantes, rol `estudiante`, cierre de `/_sesion` | Hay pruebas que confirman que un estudiante recibe 403 en todas las páginas del profesor, Metabase y Sonar |
| **2. Casos configurables** | Importar, editar, validar, versionar y publicar un caso desde el portal | El caso se carga sin tocar código y otro caso pequeño también |
| **3. Agenda y entrevista** | Reservas, sala de conversación, reloj, transcripción, registro de hechos | Un equipo de prueba hace una entrevista completa de una hora |
| **4. Acta y comprensión** | Editor del acta, comparación con los hechos y con las issues, vistas del profesor | La matriz coincide con una revisión manual de tres actas de prueba |
| **5. Product Owner** | Plan semanal, reunión, revisión automática y aprobación del profesor | Produce el seguimiento de una semana real y el profesor lo aprueba sin reescribirlo |
| **6. Ensayo** | Entrevistas simuladas (buena, mala y tramposa) y ajuste | Ninguna entrevista tramposa obtiene hechos sin preguntar; la mala obtiene claramente menos que la buena |

Las fases 1 a 4 deben estar en servicio antes de la primera semana de entrevistas. La 5 puede entrar una
semana después. La 1 no depende de ninguna decisión sobre el caso.

### Validador del caso (fase 2)

Antes de publicar comprueba que:

- cada módulo fijo tenga hechos esenciales y al menos dos clientes que lo conozcan;
- cada sistema tenga hechos no funcionales de al menos cuatro características de calidad;
- ningún hecho esencial dependa de un módulo que el equipo puede no elegir;
- no haya identificadores repetidos con significados distintos;
- los horarios de cada cliente alcancen para todos los equipos;
- haya al menos una contradicción entre clientes por sistema.

## 9. Riesgos

| Riesgo | Mitigación |
|---|---|
| El cliente inventa una regla | Solo afirma hechos desbloqueados; lo demás queda como pregunta pendiente |
| Los estudiantes usan otra IA para preguntar o escribir el acta | Preguntas atadas a la cuenta de cada integrante y sustentación sobre su propia transcripción |
| Un solo integrante hace todo | Participación por persona visible para el profesor |
| Falla el proveedor de IA durante una cita | El tiempo se pausa, la cita se reprograma y no cuenta en el tope |
| La comparación automática se equivoca | Muestra siempre la cita textual y el profesor puede corregir el estado |
| Los equipos se pasan las respuestas | Cada equipo tiene un sistema distinto |

## 10. Decisiones pendientes del profesor

1. Quinto equipo: un sistema propio o repetir uno de los cuatro.
2. Cuánto del documento del caso se entrega a los estudiantes.
3. Código del período, número de clase, calendario e integrantes de cada equipo.
4. Si el agente crea los repositorios en GitHub. Hoy solo lee, y crear exige un token con más permisos.
5. Ajuste de las rúbricas al documento del caso.
