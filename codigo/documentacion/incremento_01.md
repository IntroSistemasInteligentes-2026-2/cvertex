# CVertex Incremento 01

El conjunto de desarrollo permite probar la lectura y validación de las entradas de los notebooks 03 y 04. Contiene cinco perfiles, treinta vacantes y quince solicitudes sobre el mismo catálogo versionado. Está destinado a desarrollo y pruebas funcionales. Una evaluación independiente de rendimiento requeriría un diseño y datos apropiados para ese fin.

## Datos y contratos

Los archivos de [datos sintéticos](../datos/sinteticos/recomendadores/) siguen la propuesta de esquema 1.0.0. Cada perfil tiene una solicitud por método. Las quince solicitudes enumeran las mismas treinta vacantes en el mismo orden, con versión exacta, límite cinco y filtros excluyentes desactivados. Los perfiles y vacantes son ficticios y la fecha de consulta de las vacantes es un valor fijo del conjunto.

| Caso de prueba | Registros |
| --- | --- |
| Coincidencia directa y experiencia mínima exacta | Perfil 001 y vacante 001 |
| Tareas afines descritas con vocabulario distinto | Perfil 001 y vacante 002, perfil 004 y vacante 020 |
| Técnicas coincidentes con experiencia insuficiente | Perfil 001 y vacante 003 |
| Git ausente del texto y de las habilidades declaradas | Perfil 002 y vacante 011 |
| Java y JavaScript | Perfil 002 y vacantes 007 y 010 |
| Preferencia de modalidad distinta de la oferta | Perfil 003 y vacante 016 |
| Experiencia del perfil desconocida con mínimo explícito | Perfil 005 y vacante 025 |
| Mínimo desconocido y mínimo explícito de cero | Vacantes 006 y 004 |
| Lista vacía de habilidades requeridas | Vacante 024 |
| Vacante de un área distinta | Vacante 030 |

El prefijo de los IDs es `perfil_sint_`, `vacante_sint_`, `documento_sint_` o `solicitud_sint_`. `documentos_entrada.json` permite verificar la procedencia de los cinco perfiles en una comprobación adicional. Las entradas de los notebooks son `perfiles.json`, `vacantes.json` y `solicitudes_recomendacion.json`.

## Carga y pruebas

Con el entorno de CVertex activo, ejecuta esta carga desde la raíz del repositorio.

~~~python
from app.service.recomendacion import cargar_entradas_recomendacion

perfiles, vacantes, solicitudes = cargar_entradas_recomendacion(
    "datos/sinteticos/recomendadores"
)
~~~

Si el directorio de trabajo del kernel es `notebooks/`, usa `../datos/sinteticos/recomendadores`. La función devuelve los tres lotes de registros después de comprobar la estructura y la integridad de sus referencias. Para resolver un registro posteriormente, usa su ID junto con su versión.

`cvertex.contratos` valida la estructura, las categorías cerradas del plan y las claves únicas. Acepta un mínimo de experiencia `null` para un valor desconocido y `0` para un mínimo explícito. Los estados de comprobación admiten `sin_evidencia`. El módulo conserva los datos tal como se le entregan. Las preferencias de ubicación y modalidad son campos distintos de los requisitos profesionales.

`cvertex.referencias` verifica que existan las combinaciones exactas de ID y versión, que las ejecuciones correspondan a sus solicitudes y que las etiquetas apunten a pares existentes. Una solicitud con una lista explícita de candidatos vacía es válida. El validador de cobertura para el notebook 05 exige al menos cinco candidatos por solicitud, los mismos candidatos para las solicitudes comparadas de cada perfil y etiquetas de consenso completas. Las comprobaciones de rankings y etiquetas usan ejemplos en memoria en la suite de pruebas. El paquete de datos contiene las entradas funcionales.

Ejecuta la suite desde la raíz con `python -m pytest`. Incluye una carga de los archivos reales y una segunda carga en un directorio temporal con solo los tres archivos principales.

## Acuerdos pendientes

| Quién | Decisión |
| --- | --- |
| Manuel | Confirmar los catálogos de ubicaciones y alias antes de exigirlos en el validador. Fijar las reglas de compatibilidad para futuras versiones menores o de parche. La verificación de la disponibilidad de fuentes reales corresponde al proceso de importación del catálogo. |
| Manuel y recomendaciones | Acordar cómo conservar la versión del catálogo que la API usa para construir candidatos. Precisar si el mínimo laboral se compara con experiencia total o experiencia en el área y cómo representar en la comprobación un mínimo desconocido. |
| Juan José y recomendaciones | Acordar cómo identificar comprobaciones por habilidad y enlazarlas con fragmentos de evidencia. Definir la presentación de `sin_evidencia` y de las preferencias en las tarjetas y el asistente, y el uso de `version_politica` en cada método. |
| Equipo | Acordar dónde registrar el número de perfiles sin ganancia posible en nDCG y confirmar `k = 5` en la evaluación propuesta. Asignar el etiquetado independiente y el consenso cuando se cierre el conjunto común de evaluación. |

Referencia del contrato propuesto, secciones 2 a 6 y 9 a 11. [Plan de desarrollo de CVertex](referencias/Plan_desarrollo_CVertex.docx)
