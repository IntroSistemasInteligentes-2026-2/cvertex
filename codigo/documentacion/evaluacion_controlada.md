# Evaluación académica controlada de CVertex

`control_ficticio_v1` reúne 3 perfiles, 20 vacantes y 60 pares. La muestra quedó congelada el **7 de diciembre de 2026**, hora de Bogotá, antes de ejecutar los recomendadores. La evaluación cubre escenarios diseñados con independencia de los registros y la redacción del conjunto de desarrollo. Su alcance son las funciones y requisitos de esos escenarios. El tamaño y la selección impiden extrapolar resultados al mercado laboral real.

## Construcción y congelación

- Se redactaron declaraciones originales para instrumentación ambiental, gestión de colecciones patrimoniales y calidad de software. Cada declaración es su propio documento de entrada de tipo `texto`. Dos perfiles declaran un número de meses y uno conserva `null`.
- Se redactaron cuatro vacantes por área en monitoreo y territorio, patrimonio y cultura, calidad de software, salud y alimentos, y operaciones y servicios. Incluyen funciones del mismo oficio, funciones cercanas que requieren competencias adicionales y funciones de otros ámbitos. La redacción varía el nombre del cargo y la descripción de tareas sin asignar de antemano juicios por par.
- Los campos de requisitos enumeran las habilidades obligatorias explícitas. Las preferencias y los deseables se conservan como contexto. En vacantes, `0` significa que se acepta experiencia inicial y `null` indica que el mínimo quedó sin declarar. Los registros son `ficticio`, con URLs nulas. `fecha_consulta` registra la incorporación y consulta del catálogo ficticio al congelarlo.
- Se barajó la lista de vacantes con la semilla `20261207` antes de asignar los ID. La plantilla ciega usa la semilla `2026` entre los 60 pares versionados. Las semillas fijan el orden. La construcción de los textos fue editorial y no empleó puntajes de recomendación.

Se validaron los tres contenedores `1.0.0`, las referencias de origen y la ausencia de coincidencias de ID, textos normalizados completos y títulos de vacantes frente a los datos de desarrollo. Los textos son originales y el conjunto histórico queda fuera del experimento. Después de la congelación, conserva esta versión y su configuración para todos los métodos. Si un experimento posterior cambia entradas o hiperparámetros, debe usar otro conjunto de evaluación.

Los insumos congelados son [perfiles.json](../datos/evaluacion/control_ficticio_v1/perfiles.json), [vacantes.json](../datos/evaluacion/control_ficticio_v1/vacantes.json) y [documentos_entrada.json](../datos/evaluacion/control_ficticio_v1/documentos_entrada.json). El [manifiesto de congelación](../datos/evaluacion/control_ficticio_v1/congelacion.json) guarda sus SHA-256 en UTF-8 con saltos de línea LF, la huella del catálogo, la configuración de TF-IDF y E5 y la política `requisitos_v1`. La huella SHA-256 del manifiesto en ese formato es `6c534747c5be40194d3ef1660763c68f8ee1af8a099f41aa77843df8b7334287`.

## Reproducir y exportar los rankings

Usa el entorno Python 3.12 y la revisión local de E5 descrita en la [guía semántica](incremento_03.md). Desde la raíz de CVertex puedes ejecutar este bloque en Python. Para repetir una ejecución cambia el directorio de salida. Conserva la salida anterior como evidencia del experimento.

```python
import json
from hashlib import sha256
from pathlib import Path
from sys import prefix

from cvertex.piloto import ejecutar

datos = Path("datos/evaluacion/control_ficticio_v1")
congelacion = (datos / "congelacion.json").read_bytes().replace(b"\r\n", b"\n")
if sha256(congelacion).hexdigest() != "6c534747c5be40194d3ef1660763c68f8ee1af8a099f41aa77843df8b7334287":
    raise ValueError("Cambió el manifiesto congelado")
manifiesto = json.loads(congelacion)
for nombre, esperado in manifiesto["sha256_archivos_utf8_lf"].items():
    contenido = (datos / nombre).read_bytes().replace(b"\r\n", b"\n")
    if sha256(contenido).hexdigest() != esperado:
        raise ValueError(f"Cambió el insumo congelado {nombre}")

ejecutar(
    datos,
    Path(".cache/evaluacion_controlada/control_ficticio_v1/coordinacion"),
    conjunto=manifiesto["conjunto_evaluacion_id"], uso="piloto_independiente",
    cache_e5=Path(prefix) / "hf" / "hub",
)
```

TF-IDF, E5 Base y E5 con requisitos usan las mismas 20 candidatas versionadas por perfil, límite cinco y filtros excluyentes desactivados. Se usa TF-IDF `tfidf_v1`, E5 `multilingual_e5_base_v1` en la revisión `d13f1b27baf31030b7fd040960d60d909913633f` y el índice semántico compartido. La variante con requisitos aplica `requisitos_v1`. El ejecutor genera tres JSON de rankings, las nueve solicitudes, un manifiesto de ejecución y una plantilla ciega. Hay cinco posiciones por ejecución. En una repetición, las fechas y los identificadores de ejecución corresponden a la nueva corrida.

La comprobación técnica con E5 real desde la caché local produjo **9 rankings y 45 posiciones**. Se verificaron las referencias, el orden de candidatas y las huellas tras ejecutar. Ningún texto superó 512 tokens. La cobertura al preparar las copias es **0 de 60 pares con dos juicios** y **0 de 60 con consenso**.

## Evaluación ciega

Los archivos locales de trabajo están en `.cache/evaluacion_controlada/control_ficticio_v1/`. La carpeta `coordinacion/` queda reservada para quien organiza la evaluación. Entrega a cada persona únicamente su CSV `pares.csv` de `evaluador_a/` o `evaluador_b/` y la rúbrica. La copia `tercer_revisor/consenso.csv` está destinada a la revisión final. Cada copia contiene los 60 pares, evidencia y tres campos de juicio vacíos. Usa CSV separado por comas y UTF-8. Si lo abres en una hoja de cálculo, conserva los encabezados y los ID y vuelve a guardarlo como CSV con ese delimitador.

1. Dos evaluadores trabajan por separado con seudónimos estables. Cada uno completa `evaluador_id`, `relevancia` y `justificacion` en sus 60 filas, sin consultar el trabajo de la otra persona ni los resultados de los recomendadores. Conserva sus originales por separado.
2. Aplica la [rúbrica acordada](incremento_04.md#rúbrica). Usa `0` cuando el trabajo carece de conexión profesional razonable, `1` cuando la relación es parcial o falta evidencia sobre un criterio central y `2` cuando la relación es clara y hay evidencia para los requisitos centrales. Justifica con la evidencia del par. Distingue obligaciones, deseables y evidencia desconocida.
3. El tercer integrante accede a los dos juicios tras cerrarlos y mantiene el cegamiento frente a los rankings. Conserva la etiqueta cuando ambos coincidan. Cuando discrepen, resuelve con la rúbrica, documenta la evidencia decisiva y registra un juicio de consenso por par. En esa copia usa `evaluador_id` igual a `consenso`.
4. La coordinación comprueba **120 juicios** iniciales, dos por par, y **60 consensos**. Con las tres copias humanas completas, usa `cvertex.etiquetado.importar_juicios_csv` para importar las dos primeras juntas y el consenso aparte con `consenso=True`. Usa destinos nuevos y carga los perfiles, vacantes y solicitudes de la misma versión del conjunto mediante los validadores del contrato. `cvertex.evaluacion.validar_diseno_comparativo` coteja las solicitudes con los rankings de `coordinacion/`. `medir_cobertura` debe indicar que la cobertura es completa antes de llamar a `comparar_metricas` y `resumir_metricas`.

La comparación final reportará Precision@5 y nDCG@5 por perfil y método, con medias sobre los tres perfiles. Las 60 parejas sirven para juzgar el catálogo y construir el ideal de nDCG. La variación entre tres perfiles, las áreas elegidas y la redacción ficticia limitan lo que se puede concluir sobre otros candidatos y vacantes.
