# Incremento 08B · Preselección de una muestra histórica

La preselección contiene **10 perfiles y 40 vacantes para revisión interna**. Hay cero registros aprobados por una persona y cero registros listos para recomendar. El paquete conserva la trazabilidad local y los valores estructurados que se pueden representar sin atribuir información profesional. El conjunto ficticio del [Incremento 08](incremento_08_piloto.md) sigue separado.

El [cotejo de los 50 registros y las rutas de desbloqueo](incremento_08b_desbloqueo.md) documenta la correspondencia con la revisión pública, los bloqueos y las fichas privadas de revisión humana.

## Procedencia y bloqueo

Los dos contenedores locales declaran `Shresth786/job-resume-matching`. La ficha pública coincide en el número de perfiles y ofertas. Describe el cargo objetivo como proporcionado o inferido, y las duraciones de experiencia como estimaciones. Los JSON locales no registran la revisión descargada ni la cadena de transformación desde cada fuente primaria. La ficha muestra MIT en los metadatos y conserva una nota de licencia pendiente en el cuerpo. Hace falta aclarar el alcance de los permisos sobre los currículos y anuncios originales y la autorización para compartir los extractos de revisión. [Ficha pública del conjunto](https://huggingface.co/datasets/Shresth786/job-resume-matching)

Los 10.711 registros declaran `tipo_dato: "dataset"`. El contrato admite `real` y `ficticio`. Los perfiles carecen de `documento_id`. Las vacantes tienen `fecha_consulta: null` y `fuente_url: null`. El contrato exige una fecha de consulta y, para una vacante real, una URL de origen. El índice y el identificador local permiten localizar una fila en el archivo original. La fecha de análisis del archivo y la URL general del conjunto quedan fuera de los campos del anuncio.

El proceso lee solo `documentacion/Perfiles/perfiles.json` y `documentacion/vacantes/vacantes.json`. El CV individual, el lote de 999 perfiles y los archivos de compatibilidad de la fuente quedan fuera de la selección. La variante del lote de 999 perfiles no se cuenta como fuente independiente.

## Cribado y diversidad

1. Se reutiliza el [diagnóstico de entradas externas](incremento_05.md). Cada fila debe tener una referencia local, un ID en el formato original, una versión positiva y un área entre las cinco comparables. El perfil también debe incluir `fila_origen`.
2. Se pide un cargo con texto, una descripción de al menos 20 palabras y dos habilidades distintas con caracteres alfanuméricos. Para contarlas se aplica NFC, espacios compactados y comparación sin distinción de mayúsculas. Se excluyen coincidencias con patrones comunes de contacto, habilidades que el diagnóstico marca como frases y perfiles con señales de lenguaje de ofertas. Los patrones admiten falsos positivos y omisiones. La verificación de identidad y atribución queda pendiente.
3. Se conserva la primera fila elegible de cada ID o texto normalizado exacto. Dentro de cada área se ordena por ID y luego se baraja con semilla `2026`. Se toman registros por turnos entre áreas hasta completar la cuota o agotar los elegibles. Durante la extracción se comprueban casi duplicados por solapamiento de trigramas de palabras contra los registros ya elegidos, con Jaccard de al menos `0,80`. Este paso omite variantes textuales evidentes y requiere una revisión humana de casos semánticamente parecidos.

| Primera causa de exclusión o resultado | Perfiles | Vacantes |
| --- | ---: | ---: |
| Examinados | 9.544 | 1.167 |
| Posible contaminación con requisitos de ofertas | 4.755 | 0 |
| Posible contacto o identificador personal | 0 | 164 |
| Habilidad en forma de frase ambigua | 112 | 4 |
| Menos de dos habilidades distintas | 28 | 0 |
| Área no comparable | 16 | 0 |
| Duplicado exacto o casi duplicado descartado | 0 | 0 |
| Disponibles que quedaron fuera de cuota | 4.623 | 959 |
| Seleccionados para revisión | 10 | 40 |

Se seleccionaron 2 perfiles y 8 vacantes en cada área de desarrollo de negocios, finanzas, recursos humanos, tecnología y ventas. Las áreas de perfil se infieren en la fuente y se usan para estratificar, con verificación pendiente. El balance amplía la cobertura profesional de la revisión. Las cuotas cambian la distribución de los lotes históricos, que concentran 8.140 perfiles en tecnología.

## Mapeo conservador y revisión

| Campo | Tratamiento en el paquete de revisión |
| --- | --- |
| Identificadores y versiones | Se deriva un ID CVertex mediante SHA-256 de la fuente declarada, el tipo de registro y su ID original. Se conserva la versión de origen. El manifiesto guarda el archivo y su hash, el ID original, el índice de la fila y `fila_origen` cuando está disponible. |
| Preferencias y modalidad | Las preferencias de perfil no declaradas se representan como listas vacías. Se conserva `no_especificado` para la modalidad de las vacantes y `null` para la ubicación ausente. Las preferencias no se usan como requisitos. |
| Experiencia | Se registra `null` en ambas propuestas. Los ceros y valores positivos de origen quedan sin verificar. Para el perfil se requieren periodos o evidencia que permita revisar solapamientos. Para la vacante se confirma que el mínimo sea obligatorio y se distinga de una preferencia. |
| Texto del perfil y habilidades | Los textos originales y el cargo objetivo quedan fuera de la propuesta. Tras confirmar la procedencia, el revisor valida qué afirmaciones corresponden al candidato y cuáles son requisitos de ofertas. Puede componer `texto_perfil` con un cargo declarado, habilidades confirmadas y una descripción profesional atribuible al candidato, en ese orden y con espacios normalizados. Solo se incorporan fragmentos autorizados y sin identificadores personales. |
| Texto de vacante y requisitos | El título y la descripción se localizan en la fuente para revisión. El revisor conserva una copia depurada y clasifica los requisitos en obligatorios o deseables antes de poblar `habilidades_requeridas`. La presencia de una habilidad en la lista extraída no acredita su obligatoriedad. |
| Clasificación y origen | `tipo_dato` y `documento_id` quedan pendientes. En vacantes quedan pendientes el enlace al anuncio y la fecha acreditada de consulta. No se asignan por deducción a partir del hash ni de la URL general del conjunto. |

Cada propuesta distingue la transformación aplicada, los campos de origen omitidos, las advertencias y los pendientes. El diagnóstico de Inc. 05 encontró 19.088 errores en los perfiles de origen y 2.334 en las vacantes de origen. Las propuestas parciales conservan errores de contrato esperados. Se registraron 40 incidencias de campos de perfil ausentes y 200 incidencias de contrato en las vacantes parciales. Estos archivos se entregan para revisar evidencia, con aprobación humana pendiente.

## Reproducir y preparar el siguiente paso

Con el entorno de CVertex activo, usa un directorio nuevo dentro de `.cache/`.

```text
python -m cvertex.muestra_externa --salida .cache/piloto_08/externo_candidato
```

`informe_agregado.json` registra conteos y `manifiesto_revision.json` conserva las referencias locales y las propuestas parciales. El manifiesto está destinado a revisión interna. Guarda los originales y los juicios de revisión en acceso restringido. Los archivos históricos y el manifiesto quedan fuera de Git. El comando no genera entradas de recomendación ni juicios.

Para desbloquear el piloto, pide al responsable de la fuente la revisión descargada y la transformación de origen, los permisos y la clasificación sustentada de los registros, más las URLs y fechas de consulta de las vacantes y la evidencia de procedencia de los perfiles. Revisa los textos y conserva únicamente los fragmentos útiles y autorizados. Si la revisión descarta candidatos, documenta la reducción y aplica el mismo cribado para buscar reemplazos.

Cuando haya registros aprobados, construye en un directorio privado nuevo `perfiles.json`, `vacantes.json` y `documentos_entrada.json`. Verifica `validar_perfiles`, `validar_vacantes`, `validar_documentos_entrada` y `validar_origen_perfiles`. Repite el diagnóstico sobre el lote. Mantén la aprobación de procedencia, privacidad y calidad documentada por separado. Tras completar estas comprobaciones puede aplicarse el [flujo del Incremento 08](incremento_08_piloto.md). Las métricas quedan pendientes hasta obtener la cobertura de juicios humanos exigida.
