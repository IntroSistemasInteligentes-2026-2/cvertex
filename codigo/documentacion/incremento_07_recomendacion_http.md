# CVertex Incremento 07 · Recomendaciones por HTTP

## Seleccionar el método

Desde la raíz del repositorio, activa el entorno Python 3.12, instala el backend y levanta FastAPI.

```text
python -m pip install -e ".[dev,backend]"
python -m uvicorn main:app --host 127.0.0.1
```

El formulario de perfil permite elegir el método. Para invocarlo desde otro cliente, envía el mismo cuerpo JSON a `POST /recomendaciones` y selecciona `metodo` como parámetro de consulta.

| Valor | Orden del ranking |
| --- | --- |
| `tfidf` (predeterminado) | Similitud TF-IDF descendente |
| `embeddings` | Similitud coseno de E5 descendente |
| `embeddings_con_requisitos` | Menos incumplimientos comprobados y luego mayor similitud coseno de E5 |

Ejemplo con un perfil ficticio. El cliente puede omitir la consulta para ejecutar TF-IDF.

```http
POST /recomendaciones?metodo=embeddings
Content-Type: application/json

{"habilidades":["Python","SQL"],"experiencia_meses":null,"tipo_dato":"ficticio"}
```

Para consultar otro método con el mismo perfil, reenvía el cuerpo y añade el `perfil_id` y la `version_perfil` que devolvió la primera llamada. La API conserva la versión ante declaraciones idénticas y crea una versión al confirmar cambios. El registro y sus versiones se guardan en memoria del proceso, tal como describe la [guía del Incremento 06](incremento_06_perfil_manual.md).

La respuesta conserva los identificadores y versiones exactos, el método, las versiones de modelo y política, las candidatas y hasta cinco posiciones consecutivas. Los desempates usan el identificador y la versión de la vacante. El puntaje es una medida de similitud textual. En `requisitos_v1`, `sin_evidencia` queda fuera del conteo de incumplimientos. Para un mínimo positivo, `null` deja la experiencia sin evidencia y `0` registra un incumplimiento. La política se aplica a todas las candidatas antes de tomar los primeros resultados. Ambas variantes E5 producen el mismo puntaje para cada par.

## Modelo y caché

Para usar E5, instala las dependencias semánticas y prepara la revisión local según la [guía del Incremento 03](incremento_03.md). La API usa `hf/hub` dentro del entorno Python por defecto. `CVERTEX_CACHE_MODELOS` permite indicar otra caché en el entorno o en `.env`. El backend carga la revisión `d13f1b27baf31030b7fd040960d60d909913633f` desde archivos locales en la primera solicitud semántica de cada proceso. TF-IDF funciona sin las dependencias semánticas ni los pesos. Si el modelo no se puede cargar o usar, la solicitud semántica devuelve `503` y el usuario puede seleccionar TF-IDF.

El servicio lee y valida el catálogo configurado por `CATALOGO_VACANTES`. La huella SHA-256 canónica incluye los registros completos, sus referencias versionadas y los campos que se convierten en texto. Un cambio de contenido reconstruye el servicio incluso cuando la ruta sigue siendo la misma. El modelo queda en memoria y las dos variantes comparten el índice del catálogo activo, identificado por su huella y la configuración de E5. Cada perfil se codifica por ID, versión y texto preparado dentro de ese índice. Los procesos de FastAPI mantienen sus propias cachés.

En E5, los prefijos `query: ` y `passage: ` y los tokens especiales cuentan dentro del máximo de 512 tokens. El texto que excede el límite se trunca y puede perder información relevante. La política de requisitos también puede subir una vacante de baja similitud cuando tiene menos incumplimientos comprobados. El catálogo sintético permite verificar el comportamiento funcional. Medir pertinencia requiere los juicios humanos descritos en el [protocolo de evaluación](incremento_04.md).

## Cambios de integración y decisiones pendientes

En el backend derivado del trabajo de Manuel, el controlador existente recibe el método y el servicio selecciona el motor canónico de `cvertex`. La configuración añade la ruta de caché. Se reutilizan los DTO, el almacén del perfil manual, el endpoint de PDF y el contrato JSON `1.0.0`. Las pruebas HTTP usan un codificador simulado para comprobar el ranking y el ciclo de vida. La prueba de regresión del PDF usa un documento sintético y simula la extracción de habilidades.

Una comprobación adicional por HTTP en modo sin conexión usó el modelo E5 local, un perfil ficticio y dos vacantes sintéticas. Ambos métodos devolvieron `200` y conservaron los puntajes por vacante. `requisitos_v1` invirtió el orden al priorizar la vacante sin incumplimientos comprobados.

Se revisó `71fde10..fb0093e` de `origin/feature/entrevista`. Los cambios de Juan José en ese rango se concentraron en la fundamentación del asistente y sus pruebas. El selector se añadió solamente al formulario local de recomendaciones. La integración de ramas requiere acordar con Juan José el punto de conexión del asistente y cómo presentar la similitud y la evidencia de requisitos en su interfaz.

Queda por acordar con Manuel qué versiones constituyen el catálogo externo, cómo registrar su procedencia y cómo persistir los perfiles versionados. El equipo debe revisar el consumo de memoria y la latencia de E5 con varios procesos y con catálogos reales, incluida una representación alternativa para textos largos. La propuesta de integración queda pendiente de aprobación de Manuel y Juan José.
