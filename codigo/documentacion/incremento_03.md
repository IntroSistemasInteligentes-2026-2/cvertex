# CVertex Incremento 03

El [notebook 04](../notebooks_recomendacion/04_recomendador_semantico.ipynb) usa embeddings de E5 Base para ordenar las 30 candidatas de cada perfil. Las dos variantes comparten el mismo catálogo y los mismos vectores. El conjunto sintético sirve para pruebas funcionales y análisis cualitativo.

## Entorno reproducible

Desde la raíz del repositorio, activa el entorno Python 3.12 e instala la rueda de PyTorch para CPU y el grupo opcional.

~~~text
python -m pip install --index-url https://download.pytorch.org/whl/cpu --extra-index-url https://pypi.org/simple "torch==2.11.0+cpu"
python -m pip install -e ".[dev,semantico]"
hf download intfloat/multilingual-e5-base model.safetensors config.json modules.json sentence_bert_config.json tokenizer.json tokenizer_config.json special_tokens_map.json sentencepiece.bpe.model 1_Pooling/config.json --revision d13f1b27baf31030b7fd040960d60d909913633f --cache-dir .venv/hf/hub
~~~

El notebook busca la caché en `hf/hub` dentro del entorno Python. Si usas otro lugar, define `CVERTEX_CACHE_MODELOS` con la ruta a la caché. Selecciona el kernel de ese entorno y ejecuta todas las celdas. El adaptador carga los archivos locales y el directorio `.venv` está ignorado por Git. El SHA-256 publicado de `model.safetensors` es `a18a44fad1d0b46ded15928144138cff1135d5cc8233bdd90be5f18822de09a7`. [Pesos de la revisión](https://huggingface.co/intfloat/multilingual-e5-base/blob/d13f1b27baf31030b7fd040960d60d909913633f/model.safetensors)

La prueba se realizó en Windows x64 con Python 3.12.4, Ryzen 7 PRO 3700U y 29,9 GiB de RAM. Las versiones de PyTorch, Sentence Transformers, Transformers, Hugging Face Hub, tokenizers, safetensors, NumPy y psutil están fijadas en [pyproject.toml](../pyproject.toml). Para Linux y Colab, reproduce el entorno sobre Python 3.12 y conserva la revisión, el dispositivo y la precisión. Esos entornos quedan pendientes de validación. Para comparar valores numéricos se propone tolerancia absoluta y relativa de `1e-6` y revisar por separado posibles cambios de orden en empates próximos.

## Modelo y catálogo

`multilingual_e5_base_v1` corresponde a `intfloat/multilingual-e5-base` en la revisión `d13f1b27baf31030b7fd040960d60d909913633f`, con licencia MIT. La configuración usa CPU, FP32, cuatro hilos de PyTorch, lotes de ocho documentos y hasta 512 tokens. El perfil conserva `texto_perfil` con el prefijo `query: `. La vacante concatena `cargo` y `texto_vacante` con el prefijo `passage: `. Ambos textos usan NFC y espacios compactados. El tokenizador pertenece al modelo. El paquete normaliza los vectores una vez en L2.

La caché en memoria identifica el catálogo mediante el modelo, la revisión, la configuración de codificación y una huella SHA-256. Se calcula sobre el contenedor `1.0.0` con los registros completos de vacantes, ordenados por `(vacante_id, version_vacante)`, en JSON UTF-8 compacto y con las claves de objetos ordenadas. La huella del catálogo utilizado es `4fa0a8ad33fa6997904331c42a1087aa7d5821687959589b91b302e6aa3a973a`. Los perfiles se identifican por ID, versión y texto preparado. El modelo y los vectores se reutilizan para las dos variantes.

Como alternativa queda documentado [Multilingual E5 Small en la revisión fd1525a](https://huggingface.co/intfloat/multilingual-e5-small/tree/fd1525a9fd15316a2d503bf26ab031a61d056e98). Su viabilidad y resultados quedan por medir en CVertex.

## Mediciones de la prueba inicial

Se verificó el hash de los pesos antes de cargar el modelo desde la caché. Los tiempos de pared son de una ejecución y excluyen la descarga. El pico corresponde al conjunto de trabajo del proceso completo, medido con psutil en Windows.

| Medición | Resultado |
| --- | --- |
| Importación de PyTorch y Sentence Transformers | 13,78 s |
| Carga del modelo desde la caché, después de importar | 1,96 s |
| Codificación y normalización de 30 vacantes | 4,33 s |
| Codificación y normalización de 5 perfiles | 0,61 s |
| Pico de memoria residente del proceso | 970,2 MiB |
| Matrices de vacantes y perfiles | 30 × 768 y 5 × 768, FP32, valores finitos y norma L2 unitaria |
| Tokens con prefijos y tokens especiales | 32–40 en perfiles y 26–60 en vacantes |
| Textos que excedieron 512 tokens | 0 |

En el kernel limpio de Jupyter, la carga con importaciones tomó 16,11 s, la codificación del catálogo 4,66 s y los perfiles con ambos rankings 0,88 s. El pico de memoria residente del kernel fue de 993,3 MiB.

## Rankings y evaluación posterior

[Rankings semánticos](../salidas/rankings_semanticos.json) y [rankings con requisitos](../salidas/rankings_con_requisitos.json) contienen cinco ejecuciones por método. El coseno original se conserva en ambos archivos. La política `requisitos_v1` cuenta estados `no_cumple` sobre todas las candidatas antes de seleccionar el top 5. Los estados `sin_evidencia` y las preferencias quedan fuera del conteo.

Una vacante poco pertinente puede superar a otra mucho más relacionada si tiene menos incumplimientos verificados. Las vacantes con poca evidencia tampoco acumulan incumplimientos por ese hecho. Los ejemplos del notebook permiten observar los cambios de orden y sus causas.

Queda por acordar con Manuel qué versiones formarán el catálogo cuando haya historial y cómo persistir su identificador en la integración. Con Juan José queda acordar la presentación de similitud y evidencia de requisitos. Para la comparación formal, el equipo debe congelar modelos y candidatos, definir el conjunto de evaluación independiente y reunir las etiquetas humanas antes de calcular métricas.
