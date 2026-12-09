# Incremento 06 · Perfil manual para recomendaciones

**Estado.** Propuesta de integración pendiente de aprobación por Manuel y Juan José.

**Nota de integración local (6 de diciembre de 2026).** La rama `feature/recomendadores` se integró en `feature/entrevista` con autorización del usuario. El asistente y las entrevistas consumen el perfil y la versión confirmados para consultas web; el almacenamiento de perfiles sigue siendo local al proceso.

El flujo usa la API de recomendaciones y el formulario de revisión del prototipo integrado. La entrada manual y la extracción de PDF terminan en el mismo formulario de confirmación. Para la entrada manual basta con el entorno del backend y el catálogo sintético del repositorio.

## Ejecutar el MVP

Ejecuta estos comandos desde la raíz con Python 3.12 y el entorno del proyecto activado.

```powershell
python -m pip install -e ".[dev,backend]"
python -m uvicorn main:app --host 127.0.0.1
```

Abre la página local, pulsa **Crear perfil manual**, introduce al menos una habilidad, selecciona si el ejemplo es real o ficticio y confirma el perfil. Cargo, meses y descripción son opcionales. El formulario permanece disponible para editar después de obtener el ranking. También admite un perfil JSON preparado o un PDF. La ruta de PDF requiere un Jobicy local y muestra sus habilidades como sugerencias para corregir.

El endpoint existente `POST /recomendaciones` acepta las habilidades, `cargo_objetivo`, `experiencia_meses`, `descripcion_profesional` y `tipo_dato`. Para una edición envía también el `perfil_id` y la `version_perfil` devueltos por el ranking. Un ID de borrador sin versión se trata como alta y el servidor asigna el ID definitivo. Una edición desactualizada que difiere de la última versión recibe HTTP 409. Un perfil que ya no está en memoria recibe HTTP 404.

## 06A · Construir y validar el perfil

[perfiles.py](../app/service/recomendacion/perfiles.py) compone `texto_perfil` con cargo, habilidades y descripción en ese orden. Normaliza Unicode NFC y espacios, conserva el orden de las habilidades y elimina duplicados evidentes por mayúsculas y espacios. Las tecnologías `Java`, `JavaScript`, `C++` y `C#` conservan sus grafías. La descripción admite hasta 500 caracteres. `experiencia_meses` permanece separada y admite `null`, cero o un entero positivo. La clasificación `real` o `ficticio` se confirma explícitamente en el formulario. La clasificación indica el tipo de registro y no verifica una competencia.

Cada declaración confirmada queda representada por un documento de entrada `origen="texto"`, con `archivo_uri=null` y los campos declarados en `texto_entrada`. Su ID se resuelve contra la instantánea que se guarda junto al perfil. Esto aplica también si la declaración se preparó editando un borrador extraído de PDF. En ese caso, el documento de la recomendación representa la declaración confirmada. El backend de este MVP conserva los campos del formulario en memoria.

## 06B · Identidad y versiones

La primera confirmación crea el perfil y su versión 1. Cambiar los datos normalizados crea una nueva versión con su propio documento. Reenviar una declaración igual reutiliza la última versión. Una edición con una versión antigua y contenido diferente se rechaza para proteger las versiones ya confirmadas. El ranking conserva el par exacto de ID y versión que recibió el recomendador.

El almacén es local a un proceso y desaparece al reiniciar el servidor. Ejecuta el MVP con un solo proceso. El ID opaco y la versión permiten editar dentro del flujo mostrado. El prototipo carece de autenticación y está pensado para revisión local. La persistencia entre sesiones, la retención y la autorización de ediciones requieren acuerdo con Manuel antes de exponer el backend a otros usuarios.

## 06C · Recomendadores

El servicio HTTP existente usa el `RecomendadorTfidf` canónico de `src/cvertex/`. El mismo perfil validado se puede pasar a `RecomendadorSemantico` con solicitudes `embeddings` o `embeddings_con_requisitos`. La prueba sintética usa un codificador controlado para validar ambos métodos E5 y la reutilización de los puntajes. Los tres algoritmos y los notebooks existentes conservan sus módulos y entradas. Habilitar E5 en HTTP queda separado del MVP TF-IDF.

## Procedencia del código y revisión del equipo

Los siguientes archivos se incorporaron selectivamente desde el commit [71fde1087375f8894acaff1e5b2aaf38c80c5954](https://github.com/BryanSantiagoo/cvertex/commit/71fde1087375f8894acaff1e5b2aaf38c80c5954) de `feature/entrevista`.

- **Entrada y presentación.** `main.py`, `app/__init__.py`, `app/static/index.html`.
- **Configuración y controladores.** `app/configuration/settings.py`, `app/controllers/helloworld.py`, `app/controllers/recomendaciones.py`, `app/controllers/skills.py`.
- **DTO y errores.** `app/domain/enums_recomendacion.py`, `app/domain/perfil_dto.py`, `app/domain/recomendacion_dto.py`, `app/exceptions/errors.py`, `app/exceptions/recomendacion.py`.
- **Servicios y utilidades.** `app/service/pdf_to_text.py`, `app/service/str_cv_a_perfil.py`, `app/service/recomendacion/servicio.py`, `app/useCase/get_skills_from_cv.py`, `app/utils/text.py`.

El cambio sobre el trabajo de Manuel se concentra en el DTO editable, los errores de edición, el controlador y el servicio de recomendaciones. El adaptador anterior se reemplaza por el registro y la composición de [perfiles.py](../app/service/recomendacion/perfiles.py). El servicio llama a las implementaciones canónicas de contratos, referencias y TF-IDF. El módulo de extracción de PDF y Jobicy conserva el código de origen. La entrada FastAPI registra las rutas de este flujo y usa logging estándar. En el HTML integrado se mantuvieron el formulario, la extracción, los JSON preparados y el ranking. El asistente queda en la rama de origen para su revisión separada.

- **Manuel** revisa la clasificación explícita, la procedencia documental y la transición de borrador a perfil confirmado. Las políticas de persistencia y vigencia deben definirse antes de cambiar el almacenaje.
- **Juan José** revisa la entrada manual y los mensajes de confirmación. Una futura integración del asistente debe consumir la versión confirmada y enlazarla con el ranking que vio el usuario.
- **Nuestro módulo** entrega la composición, las pruebas de compatibilidad y el uso de un único conjunto de recomendadores. El esquema JSON compartido permanece en 1.0.0. Si se necesita otro contrato de transporte o procedencia, se acuerda antes de incorporarlo.
