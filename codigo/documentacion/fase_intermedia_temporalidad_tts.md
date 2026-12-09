# Fase intermedia: temporalidad de datos y voz del entrevistador

## Alcance y política

CVertex conserva perfiles confirmados **en memoria** y entrevistas y conversaciones en el SQLite local `app/data/entrevistas.sqlite3`. Cada entrevista guarda dentro de su documento JSON la instantánea de perfil y vacante, respuestas, evaluaciones y transcripciones. Cada conversación guarda su instantánea y mensajes en otro documento JSON. No se cambiaron los contratos públicos `1.0.0` ni los motores de IA.

Los registros **nuevos** de entrevistas y conversaciones caducan, por defecto, 24 horas después de la última escritura válida. El plazo se configura con `CVERTEX_RETENCION_HORAS` (valor mayor que 0 y hasta 720) en el entorno o `.env`; reinicia FastAPI tras cambiarlo. Los perfiles confirmados en memoria siguen el mismo plazo; una lectura válida del perfil o una confirmación lo renueva. Una lectura de entrevista o conversación no renueva su plazo; registrar una respuesta, transcripción, evaluación o mensaje sí lo hace. Los estados HTTP expirados devuelven `410` con un mensaje controlado. Tras una limpieza física posterior pueden devolver `404`.

Crear una conversación desde una entrevista y enviarle un mensaje válido renuevan también la caducidad de la entrevista que aporta la evidencia. Esa renovación actualiza solo la columna interna de expiración; no altera `revision`, preguntas, respuestas ni evaluaciones. Si se elimina la entrevista, desaparecen sus conversaciones vinculadas para no conservar referencias huérfanas.

Las inferencias en curso reservan temporalmente el registro hasta 30 minutos sin cambiar su revisión: Qwen3, evaluación de entrevista y Whisper pueden terminar aunque el plazo venza durante la operación. La actualización final conserva el control optimista por `revision` y renueva la caducidad. Varias operaciones concurrentes tienen un contador de protecciones; una operación terminada no libera la reserva de otra. Una reserva interrumpida vence por sí misma. Una inferencia que supera 30 minutos puede recibir un conflicto controlado y necesitar repetición. El plazo de protección no equivale a una extensión permanente de la retención.

## Migración y limpieza

La migración añade columnas internas `expira_en`, `protegido_hasta` y `protecciones` a las dos tablas, sin modificar el JSON. Los registros anteriores quedan con `expira_en = NULL`: **no se eliminan ni se les aplica caducidad retrospectiva**. La limpieza diferida se ejecuta al crear o consultar registros vigentes, procesa hasta 100 vencidos por llamada y puede invocarse explícitamente con `RepositorioEntrevistas.limpiar_vencidos()` y `RepositorioConversaciones.limpiar_vencidos()`. Es idempotente, omite registros protegidos y nunca toca filas heredadas. Sin tráfico, los registros expirados pueden seguir físicamente en SQLite hasta la siguiente limpieza, aunque la API ya no permite usarlos.

Para borrar registros anteriores de forma controlada, identifica primero sus IDs mediante una consulta local de solo lectura y usa `DELETE /asistente/conversaciones/{id}` o `DELETE /entrevistas/{id}` para cada ID elegido. No se ejecutó un borrado masivo en este incremento. Eliminar una entrevista borra dentro de la misma transacción sus conversaciones vinculadas; si la entrevista o una conversación asociada está en uso, devuelve `409`. Eliminar una conversación borra sus mensajes e instantánea y deja intacta la entrevista. Las salidas históricas de notebooks, copias externas, archivos personales ajenos y audios fuera de estos repositorios no quedan cubiertos por esas operaciones.

## React y TTS

`InterviewPage` conserva todas las preguntas escritas y ofrece «Escuchar pregunta», «Repetir pregunta» y «Detener voz». `useQuestionSpeech` utiliza la API `window.speechSynthesis`: prefiere `es-CO`, luego otra voz española y finalmente el idioma `es-CO` con la voz predeterminada del navegador, a velocidad 1. La lectura es manual; no se activa automáticamente el micrófono. Al iniciar la grabación, cambiar de pregunta o abandonar/desmontar la página, se cancela la reproducción. Si el navegador no dispone de TTS, la entrevista sigue mostrando las preguntas por escrito y la captura de audio continúa disponible.

React ofrece eliminación de la conversación o entrevista activa con confirmación. Un `410` muestra un mensaje de caducidad y un enlace para regresar al flujo inicial. No se guarda CV, audio ni historial en `localStorage`.

## Pruebas focalizadas

- **Python:** 84 pruebas aprobadas de temporalidad, perfiles, entrevistas, chatbot y voz, con SQLite temporal, reloj controlado y proveedores simulados. Cubren vigencia, renovación, expiración, limpieza, migración de tablas antiguas, eliminación vinculada, revisión optimista, renovación de la entrevista desde su conversación y operaciones de Whisper/Qwen3 simuladas que cruzan el vencimiento. Además, 70 pruebas focalizadas de métodos de recomendación y asistente aprobaron: **154 pruebas en total**, en dos ejecuciones sin solapamiento.
- **React:** `npm run typecheck` y `npm run build` aprobados.
- **Edge headless:** una entrevista de voz existente mostró tres preguntas y controles TTS. Se sustituyó `speechSynthesis` por un doble del navegador: registró lectura y repetición de la primera pregunta, lectura de la segunda, detención manual y cancelación al cambiar de pregunta, pulsar grabar y salir de la página. Otro recorrido con TTS no disponible mostró el mensaje de respaldo y ningún botón de escucha. Esta prueba verifica interacción y limpieza; **no verifica sonido audible ni un micrófono físico**.
- No se ejecutó la suite integral ni inferencias reales nuevas de Qwen3 o Whisper en esta fase. Las regresiones no cubiertas por las pruebas focalizadas quedan para la validación final.

## Limitaciones

No hay cuentas, autorización por propietario ni cifrado en reposo. Un ID conocido no demuestra derecho de acceso. La aplicación sigue siendo un prototipo local con datos sintéticos o autorizados; no debe exponerse públicamente con datos personales. La caducidad no borra copias de seguridad externas ni resultados de notebooks. Los perfiles en memoria se pierden al reiniciar el proceso, mientras que entrevistas y conversaciones vigentes se recuperan desde SQLite. El motor TTS y la calidad de la voz dependen del navegador y de las voces instaladas en el equipo.
