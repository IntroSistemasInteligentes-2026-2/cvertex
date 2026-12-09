# Incremento 08 · Piloto de evaluación

## Inventario y selección

| Fuente | Evidencia disponible | Uso aprobado en este incremento |
| --- | --- | --- |
| `desarrollo_sintetico_v1` | 5 perfiles, 30 vacantes y referencias de origen resolubles en el contrato `1.0.0`. Los registros son ficticios y se usaron en los incrementos anteriores. | Prueba técnica reproducible y ensayo de la plantilla. |
| Lotes históricos de Manuel | El diagnóstico agregado detectó errores por registro en los 9.544 perfiles y las 1.167 vacantes. En perfiles incluye campos ausentes y categorías incompatibles. En vacantes incluye tipos o categorías incompatibles y procedencia por confirmar. Hay posibles anomalías en experiencia y clasificación de textos. | Se conservan como fuentes privadas para revisión de Manuel. |
| Extracción individual y lote de 999 perfiles | El perfil individual llega como objeto externo y el lote como lista. Ambos presentan errores de contrato. Quedan por verificar experiencia y clasificación de habilidades en el perfil individual. Los 999 perfiles carecen de experiencia estructurada conocida en el diagnóstico. | Ejemplos de diagnóstico de entradas externas. |

El diagnóstico del [Incremento 05](incremento_05.md) distingue la presencia de información, su conformidad estructural y la necesidad de revisión humana. Una URL o una referencia declarada requiere corroboración para considerarse procedencia verificable. La condición histórica, la vigencia del anuncio y el permiso de uso se registran por separado. Se conserva `null` para experiencia desconocida y `0` para un cero explícito y sustentado. `fecha_consulta` debe corresponder a una consulta acreditada. Las ofertas reales necesitan `fuente_url` según el contrato. Los campos cuya verificación sigue pendiente se excluyen de la selección si son obligatorios o impiden juzgar el par.

Las puntas remotas consultadas fueron `cbff245` en `mergue_proyects` y `fb0093e` en `feature/entrevista`. La integración trasladó módulos a `app/service/recomendacion` en esa rama. El avance del asistente cambió su fundamentación y artefactos de prueba. La revisión de las referencias e inventarios remotos no identificó una nueva entrega revisada para el piloto. Este flujo importa los módulos canónicos `cvertex` de `feature/recomendadores`.

### Qué necesita entregar Manuel

1. Una copia de trabajo en un directorio de acceso restringido con `perfiles.json`, `vacantes.json` y `documentos_entrada.json` como contenedores `1.0.0`. Los perfiles deben estar seudonimizados y sus `documento_id` deben resolver a una fuente autorizada. Aporta evidencia de fechas y de experiencia cuando existan. Para vacantes reales, conserva la URL de origen y la fecha de consulta corroboradas. Conserva los originales bajo su custodia.
2. Un registro de selección separado con identificador del lote, fuentes y permisos, criterios de inclusión, exclusiones, áreas, niveles y fecha de revisión. Aclara si cada fuente es histórica, ficticia o contemporánea y qué campos requieren revisión humana. Registra los cambios en las copias de trabajo y quién los verificó. Los evaluadores deben recibir la evidencia profesional seudonimizada. La correspondencia con las fuentes originales queda restringida a quienes la necesiten.
3. Una instantánea de aproximadamente **10 perfiles y 40 vacantes** con una versión por entidad. Incluye varias áreas, idiomas y niveles de experiencia, con vacantes relacionadas y de otras áreas. Elige antes de ver los rankings. Excluye duplicados y registros ya usados para desarrollar o ajustar los métodos. Si la revisión deja menos registros, documenta las exclusiones y el tamaño final. La propuesta anterior de **3 perfiles y 20 vacantes** sirve como alcance reducido. El protocolo requiere al menos cinco candidatas por perfil.

Con 10 perfiles y 40 vacantes habrá 400 pares, 800 juicios independientes y 400 decisiones de consenso. El tamaño definitivo depende de la procedencia, la calidad y el tiempo disponible para etiquetar. Los lotes privados actuales quedan fuera de esa selección y de las mediciones.

## Ejecutar y reproducir

Activa el entorno Python 3.12 con las dependencias semánticas y la caché local de la [guía del Incremento 03](incremento_03.md). Desde la raíz del repositorio, ejecuta el flujo con insumos ficticios y un destino nuevo.

```text
python -m cvertex.piloto --datos datos/sinteticos/recomendadores --salida .cache/piloto_08/prueba_local --conjunto desarrollo_sintetico_v1 --uso desarrollo --medir
```

El comando admite `--cache-e5` para indicar la caché local. Los pesos se cargan desde esa caché. Para un conjunto aprobado utiliza `--uso piloto_independiente`, su identificador y las rutas privadas de entrada y salida. `--medir` es opcional y se utiliza únicamente con autorización para medir ese conjunto. La plantilla incluye textos profesionales de los dos lados del par, así que debe recibir el mismo tratamiento de acceso que los datos.

El flujo valida estructura y referencias, ordena las candidatas por identificador y versión y crea una solicitud de cada método por perfil. Los tres métodos reciben las mismas versiones y el mismo orden, límite cinco y filtros excluyentes desactivados. TF-IDF ajusta el vocabulario sobre el catálogo congelado. E5 Base utiliza la revisión `d13f1b27baf31030b7fd040960d60d909913633f`, CPU, precisión FP32 y coseno sobre vectores normalizados. Ambas variantes semánticas usan el mismo índice. `requisitos_v1` cuenta los incumplimientos comprobados y usa el coseno como segundo criterio. Los empates usan ID y versión de la vacante.

El destino recibe los tres archivos de ranking, las solicitudes, una plantilla ciega y `manifiesto.json`. El manifiesto se escribe al final y registra la configuración efectiva, las huellas de los archivos y del catálogo, el número de ejecuciones, los tokens y la cobertura al exportar. Conserva la instantánea y el manifiesto juntos para repetir el experimento con las mismas entradas. Los identificadores y las fechas corresponden a cada ejecución.

## Resultados de la prueba técnica

La ejecución local sin conexión utilizó los 5 perfiles y 30 vacantes ficticios, con E5 real. Se exportaron 5 ejecuciones por método, para un total de 15 rankings y 75 resultados. Las referencias, las posiciones y los desempates se validaron antes de exportar. En los resultados compartidos se comprobó la igualdad del coseno entre las dos variantes E5. La repetición semántica con los perfiles en caché conservó los resultados. Una segunda ejecución completa coincidió en los rankings salvo sus identificadores y fechas de ejecución. Las solicitudes y la plantilla ciega coincidieron byte a byte.

El tokenizador real contó los prefijos y tokens especiales antes de truncar. Excedieron 512 tokens **0 de 5 perfiles** y **0 de 30 vacantes**. Los máximos fueron 40 y 60, respectivamente. Las descripciones largas externas requieren otra comprobación tras su selección. E5 conserva el truncamiento actual.

| Etapa | Tiempo | RSS del proceso al terminar |
| --- | ---: | ---: |
| Ajuste de TF-IDF | 0,036 s | 105 MiB |
| Cinco consultas TF-IDF | 0,015 s | 105 MiB |
| Importación de dependencias y carga de E5 | 17,15 s | 607 MiB |
| Construcción del índice E5 | 6,72 s | 959 MiB |
| Consultas iniciales de ambas variantes E5 | 1,36 s | 960 MiB |
| Repetición de ambas variantes con perfiles en caché | 0,005 s | 960 MiB |

Los tiempos corresponden a una ejecución en Windows con Python 3.12.4. Las consultas incluyen la validación y la generación del ranking. La memoria es una lectura al final de cada etapa. El tiempo y la memoria en otros entornos o con catálogos externos quedan por medir.

## Etiquetar y cerrar la cobertura

1. El coordinador congela el lote, su manifiesto y los rankings. Entrega una copia de `plantilla_etiquetado.csv` a cada evaluador. Comparte la evidencia y las referencias versionadas. El CSV tiene orden reproducible con semilla `2026`. Si se abre en una hoja de cálculo, importa los campos de texto como texto.
2. Dos evaluadores con seudónimos estables califican sus copias de forma independiente, sin ver métodos, posiciones, puntajes ni el trabajo del otro. Usan la [rúbrica del Incremento 04](incremento_04.md) y registran 0, 1 o 2 en `relevancia`, además de `evaluador_id` y `justificacion`. Mantienen intactos los identificadores y versiones.
3. Conserva los dos archivos originales de juicios. El tercer revisor resuelve discrepancias con la rúbrica y la evidencia, con acceso a las dos justificaciones y sin acceso a los rankings. Registra la razón del consenso. En coincidencias se conserva la etiqueta acordada. El archivo de consenso utiliza `evaluador_id=consenso` y una decisión por par.
4. Importa las dos copias con `cvertex.etiquetado.importar_juicios_csv` y el consenso por separado con `consenso=True`. Carga los rankings con `cvertex.evaluacion.cargar_rankings`, valida el diseño con `validar_diseno_comparativo` y comprueba `medir_cobertura`. Publica Precision@5 y nDCG@5 únicamente cuando la cobertura sea completa, con dos juicios y un consenso en **cada par**. Para el informe, compara los métodos por perfil.

La cobertura de la prueba es **0/150** con dos juicios y **0/150** con consenso. La ejecución solo produjo artefactos técnicos y una plantilla vacía.

## Riesgos y acuerdos

- **Sesgo de selección.** Incluye áreas, niveles y fuentes variadas y registra qué registros se excluyeron. Un conjunto pequeño o concentrado en una fuente limita la generalización. La prueba sintética ya se usó durante el desarrollo.
- **Fuga de información.** Congela datos, configuración y rankings antes de entregar la plantilla. Los juicios solo se abren al completar el proceso ciego. Si las etiquetas se usan para ajustar la política, se necesita otro conjunto para evaluar ese ajuste. Mantén los CSV y documentos privados en almacenamiento restringido.
- **Manuel** debe confirmar la procedencia y vigencia, revisar los campos estructurados y entregar la instantánea versionada con permisos claros.
- **Juan José** debe acordar con el equipo cómo entregar la evidencia ciega y cómo mostrar después `sin_evidencia` y los incumplimientos en la interfaz. El equipo debe asignar los dos evaluadores y el tercer revisor.
