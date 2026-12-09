# Chatbot de orientación profesional de CVertex

## Objetivo y capacidades

El chatbot amplía el Incremento 06 sin sustituir `POST /asistente/consultar`. Permite conversar sobre el perfil confirmado, una vacante del top 5 y una entrevista explícitamente seleccionada. Puede explicar datos documentados y sugerir práctica profesional; las sugerencias son orientativas, no diagnósticos de capacidad ni garantías de contratación.

## Arquitectura y fuentes

`app/controllers/conversaciones.py` expone HTTP; `app/service/asistente/conversaciones.py` prepara contexto, consulta el proveedor `ProveedorAsistente` de `llm.py` y valida la salida; `app/repository/conversaciones.py` guarda el historial en una tabla SQLite del archivo local usado por entrevistas. Los DTO de `app/domain/conversacion_dto.py` son nuevos; el contrato público 1.0.0 del asistente original permanece intacto.

Al crear desde perfil, `ServicioRecomendacion.preparar_contexto()` verifica la versión confirmada y el método, recalcula el top 5 y comprueba que la vacante seleccionada pertenece a él. Se guarda una instantánea del perfil y evidencias del perfil, ranking y vacante seleccionada. La conversación no depende después del almacén de perfiles en memoria. Los identificadores de evidencia se derivan de origen, campo, entidad, versión y valor, como en el Incremento 06.

Al crear desde una entrevista, se usa la instantánea de perfil y vacante guardada por `ServicioEntrevistas` en SQLite. No se toma un perfil enviado por el navegador. En cada pregunta se vuelve a consultar esa entrevista: las evaluaciones nuevas pueden incorporarse a la conversación; las respuestas del chatbot ya emitidas conservan sus fuentes originales. Se leen preguntas, respuestas confirmadas, evaluaciones y resumen. Una transcripción provisional no se usa como respuesta; la voz debe estar confirmada y su `texto_final` debe coincidir con la respuesta registrada. No se compara el historial de varias entrevistas.

La recuperación se limita a 18 evidencias y a 12 000 caracteres de instrucciones más datos por turno. Se envían hasta cuatro intercambios recientes, con una respuesta anterior de hasta 650 caracteres por intercambio. El historial ayuda a interpretar referencias de seguimiento, pero nunca se convierte en fuente de hechos. Las consultas de habilidades excluyen hechos de experiencia que no son pertinentes. No se agregó base vectorial.

## Contratos HTTP

| Ruta | Entrada | Resultado |
|---|---|---|
| `POST /asistente/conversaciones` | `perfil` confirmado y opcionalmente `metodo_recomendacion`, `vacante_id`, `version_vacante`; o `entrevista_id` | `201` y conversación con ID del servidor |
| `GET /asistente/conversaciones/{id}` | ID de conversación | Estado, referencias e historial ordenado |
| `POST /asistente/conversaciones/{id}/mensajes` | `mensaje_id` estable del cliente y `texto` de 1–500 caracteres | Conversación con el nuevo mensaje validado |

La conversación tiene `version_esquema: 1.0.0`, estado `lista` o `procesando`, perfil y versión, método, vacante/entrevista opcionales, fechas y mensajes. Cada respuesta registra `respondida` o `informacion_insuficiente`, texto, fuentes, advertencias, modelo, versión de prompt e intentos. `POST /asistente/consultar` conserva su contrato y comportamiento.

## Historial, concurrencia y errores

SQLite guarda una revisión por conversación. Una reserva optimista impide dos inferencias simultáneas sobre el mismo historial. Un `mensaje_id` ya completado y texto idéntico devuelve el resultado previo; texto distinto produce 409. Una inferencia fallida libera la reserva y no guarda un mensaje del asistente como exitoso. Si el proceso se interrumpe durante una inferencia, una reserva antigua puede recuperarse al reintentar después de siete minutos; un token interno impide que el turno anterior sobrescriba el nuevo. Las escrituras usan `UPDATE` condicionado por revisión. Errores del modelo conservan los códigos controlados existentes (502/503/504), y no se registran CV o conversaciones completos en logs.

## Fundamentación y Qwen3

El transporte sigue siendo `ProveedorAsistente` y, por defecto, Ollama con `qwen3:4b-instruct-2507-q4_K_M`. El prompt `orientacion_conversacional_v1` recibe instrucciones separadas de los datos. La salida JSON exige estado, respuesta, IDs de evidencia y advertencias. Se rechazan IDs inexistentes o duplicados; las referencias mencionadas en prosa también deben estar en el conjunto recuperado. Para conversaciones de vacantes se conserva `validar_afirmaciones()` del Incremento 06 con sus comprobaciones estructuradas. Para entrevistas se contrastan los puntajes citados con fuentes de evaluación del criterio correspondiente, se verifica la afirmación de cuál promedio es el menor y se rechazan evaluaciones inventadas cuando no existen. Las cifras de experiencia requieren una fuente concordante. Si no hay entrevista evaluada, el servicio responde `informacion_insuficiente` sin invocar Qwen3. Un único reintento corrige salidas inválidas; después devuelve 502. Las verificaciones son acotadas, no una garantía general de fidelidad semántica.

## React

`StartConversation` crea una conversación desde el perfil confirmado, una tarjeta de vacante o la página de entrevista. `ChatPage` usa `/asistente/:conversacionId`, recupera el historial por GET después de recargar y muestra respuestas, fuentes, advertencias, carga y errores mediante texto JSX. El cliente `shared/api/chats.ts` reutiliza `requestJson`; no guarda historiales en `localStorage`. Los IDs de mensaje generados por React permiten recuperar un envío incierto sin duplicar el mensaje. Una entrevista recuperada por URL puede iniciar conversación sin ranking React.

## Ejecución y pruebas

Desde la raíz: `.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000`. Desde `frontend/`: `npm run dev`; Vite redirige `/api` a FastAPI. Para Qwen3, Ollama debe estar activo y el modelo local instalado. Las pruebas simuladas usan proveedores dobles y SQLite temporal; no descargan modelos. Ejecuta `.\.venv\Scripts\python.exe -m pytest -q`, `npm run typecheck` y `npm run build`.

La prueba con proveedor simulado cubre creación, perfil mínimo/versionado, top 5, recuperación tras reconstruir el servicio, seguimiento, límites de contexto, duplicados, concurrencia, error del proveedor, rechazo de referencias y puntajes inventados, entrevista parcial o pendiente y rechazo de la afirmación falsa de que una respuesta confirmada no mencionó meses cuando dice «doce meses». Otra prueba comprueba que citar el promedio verdadero de claridad no permite afirmarlo falsamente como el menor. Son 16 pruebas específicas. La suite completa terminó con **372 pruebas y 10 subpruebas aprobadas**; `npm run typecheck` y `npm run build` aprobaron. El proveedor simulado no demuestra calidad de Qwen3.

**Inferencias reales y navegador (8 de diciembre de 2026).** Con Ollama y `qwen3:4b-instruct-2507-q4_K_M`, React confirmó un perfil sintético con Python, SQL y 12 meses, recibió cinco recomendaciones TF-IDF y abrió una conversación sobre la primera vacante. La primera consulta de habilidades produjo HTTP 502: el modelo añadió una conclusión sobre experiencia sin citar su comprobación. Se limitó la recuperación para consultas solo de habilidades, sin relajar el verificador. Al reintentar en React, Qwen3 respondió HTTP 200 en un intento con seis fuentes verificadas: habilidades de perfil, requisitos de vacante y comprobaciones `cumple` de Python y SQL. Una pregunta de seguimiento sobre las fuentes respondió HTTP 200 y se comprobó que hacía referencia a esa misma coincidencia. Después de reiniciar FastAPI, la conversación conservó su historial; una recarga real de Edge mostró las dos respuestas, sus seis fuentes por turno y el modelo utilizado.

Desde una entrevista de reglas recuperada por URL se creó otra conversación sin ranking cargado en React. La primera pregunta real sobre el menor promedio produjo HTTP 502; el verificador del Incremento 06 interpretaba el puntaje de entrevista como similitud del ranking. Se acotó ese verificador a conversaciones con comprobaciones de vacante. En el siguiente intento Qwen3 devolvió HTTP 200 con el promedio mínimo correcto de pertinencia (1/2), pero añadió una ausencia falsa de meses: la tercera respuesta guardada dice «doce meses». Ese resultado se conserva como registro de prueba **inválida en contenido**, aunque HTTP 200. Se añadió una verificación específica contra respuestas confirmadas y una prueba de regresión; las transcripciones provisionales quedan excluidas de ese control. Una conversación nueva con este control devolvió HTTP 200 en un intento, con pertinencia 1/2 y 12 fuentes que incluyen el resumen y sugerencias de evaluación. Después se añadió la comparación determinista del criterio mínimo con los cuatro promedios; la salida real guardada se **reprodujo sin nueva inferencia** contra el validador final y fue aceptada con 12 fuentes. La recomendación de practicar verificación y evidencia se apoya en las sugerencias de las preguntas 1 y 2. Qwen3 agrupó también la pregunta 3, cuya sugerencia registrada se refiere a hacer explícita una acción de verificación: es una generalización que requiere lectura humana antes de usar la orientación como juicio profesional. No se alteraron las salidas históricas ni las evaluaciones de entrevista.

## Privacidad y límites

SQLite conserva instantáneas de perfil, evidencia y conversación sin cifrado en reposo. No hay autenticación ni control de acceso por propietario: conocer un ID no equivale a autorización. Úsese solo con datos sintéticos o autorizados en un entorno local. Antes de desplegar públicamente se requieren autenticación, permisos, retención y borrado de datos. El ranking queda fijado al crear una conversación; las evaluaciones de la entrevista seleccionada se consultan de nuevo en cada turno. Una comparación entre vacantes se limita a cargos, posiciones y puntajes del top 5 capturado; no se infieren detalles de ofertas no seleccionadas. El transporte Ollama está aislado detrás de `ProveedorAsistente`, por lo que otro motor futuro podrá implementar esa interfaz sin cambiar controladores ni DTO.
