# Incremento 04 · Evaluación comparativa

El [notebook 05](../notebooks_recomendacion/05_evaluacion_recomendadores.ipynb) usa los tres rankings versionados de [salidas](../salidas/) y los [datos sintéticos](../datos/sinteticos/recomendadores/). El [plan de desarrollo](referencias/Plan_desarrollo_CVertex.docx) define el contrato de referencia. Las pruebas funcionales verifican las fórmulas y la integridad de los datos. El análisis exploratorio describe puestos y comprobaciones de requisitos. La pertinencia laboral se evalúa mediante juicios humanos.

El conjunto `desarrollo_sintetico_v1` incluye cinco perfiles, treinta vacantes y 150 pares. Los tres métodos usan las mismas candidatas ordenadas y versionadas por perfil. Las políticas y los rankings de los incrementos previos se conservan. La huella **SHA-256** del catálogo es `4fa0a8ad33fa6997904331c42a1087aa7d5821687959589b91b302e6aa3a973a`. El notebook la verifica usando el contenedor 1.0.0, los registros completos ordenados por ID y versión y una serialización JSON UTF-8 compacta con las claves de objeto ordenadas.

## Rúbrica

| Etiqueta | Pertinencia global |
| --- | --- |
| 0 · No pertinente | Las tareas o competencias del cargo no tienen una conexión profesional razonable con el perfil. |
| 1 · Parcialmente pertinente | Existe una relación plausible. Una brecha obligatoria o evidencia insuficiente en un criterio central limita la recomendación. |
| 2 · Altamente pertinente | El perfil se relaciona claramente con las tareas y aporta evidencia sobre los requisitos obligatorios centrales. |

En `justificacion` separa «Relación profesional», «Obligatorios», «Deseables» y «Evidencia desconocida o insuficiente». Cita el fragmento o campo que respalda el juicio. Registra un incumplimiento únicamente cuando la evidencia permite comprobarlo. Una habilidad ausente se registra como desconocida. La evidencia es insuficiente cuando existe alguna señal y su alcance o duración no permite decidir. Si hay ambigüedad, explica qué falta y cómo afecta la etiqueta.

Un mínimo de experiencia de `0` indica que no se exige experiencia previa. Un mínimo nulo indica que la vacante no lo declara. Si el perfil informa experiencia global sin especificar el área, deja constancia cuando el requisito exige experiencia en un cargo o sector concreto. Los deseables y las preferencias de ubicación o modalidad se pueden anotar por separado. Úsalos como contexto sin convertirlos en obligaciones profesionales.

## Etiquetado ciego y consenso

1. Entrega sendas copias de la [plantilla CSV](../datos/evaluacion/desarrollo/plantilla_etiquetado.csv) a dos evaluadores identificados con seudónimos estables. Cada copia contiene los 150 pares y la evidencia del perfil y de la vacante. La plantilla usa coma como separador y UTF-8 con BOM. «No declarado» representa un valor nulo y las celdas de listas vacías indican que no hay elementos declarados.
2. Cada evaluador completa `evaluador_id`, `relevancia` y `justificacion` de forma independiente. Conserva los identificadores, versiones y encabezados. Los evaluadores trabajan en copias separadas, sin consultar los juicios del otro, los rankings, los métodos ni los puntajes. Se pueden dividir las sesiones en bloques de 50 pares.
3. Cuando ambos juicios estén cerrados, revisa coincidencias y discrepancias. Conserva ambos archivos de origen. Registra una decisión de consenso por par. En coincidencias debe conservarse la etiqueta acordada y justificarse. Para discrepancias, un tercer revisor aplica la rúbrica, revisa las justificaciones y documenta qué evidencia resolvió el caso. Elige el nivel por criterio, sin promediar las etiquetas. El consenso se registra en una tercera copia con `evaluador_id` igual a `consenso`. Mantén esa revisión ciega a los rankings.
4. Para convertir los CSV, abre Python desde la raíz con `.venv` activo. Los nombres del ejemplo son rutas a los archivos humanos terminados. La importación valida el esquema 1.0.0, las referencias versionadas y los duplicados antes de escribir. Las filas sin anotación se omiten y las parcialmente anotadas se rechazan. Cada destino debe ser nuevo para proteger una importación anterior.

   ```python
   from pathlib import Path

   from app.service.recomendacion.etiquetado import importar_juicios_csv
   from app.service.recomendacion.referencias import cargar_entradas_recomendacion

   perfiles, vacantes, _ = cargar_entradas_recomendacion("datos/sinteticos/recomendadores")
   evaluacion = Path("datos/evaluacion/desarrollo")

   importar_juicios_csv(
       ["evaluador_a.csv", "evaluador_b.csv"],
       evaluacion / "etiquetas_relevancia.json",
       perfiles,
       vacantes,
   )
   importar_juicios_csv(
       ["consenso.csv"],
       evaluacion / "etiquetas_consenso.json",
       perfiles,
       vacantes,
       consenso=True,
   )
   ```

5. Ejecuta todas las celdas del notebook 05 con el kernel del entorno de desarrollo. La publicación requiere dos juicios y consenso válido para cada uno de los 150 pares. Antes de ello se muestra el avance y el efecto de la política de requisitos. Después de comprobar la cobertura, el notebook genera los resúmenes `metricas_recomendadores.json` y `analisis_errores.json` junto a los archivos de evaluación. Conserva junto al análisis el identificador del conjunto, sus versiones y la huella del catálogo.

La plantilla se regenera desde la raíz con los insumos versionados. El orden se obtiene con la semilla fija `2026` sobre los pares ordenados por sus claves completas.

```python
from app.service.recomendacion.etiquetado import exportar_plantilla_etiquetado
from app.service.recomendacion.evaluacion import cargar_rankings, validar_diseno_comparativo
from app.service.recomendacion.referencias import cargar_entradas_recomendacion

perfiles, vacantes, solicitudes = cargar_entradas_recomendacion("datos/sinteticos/recomendadores")
rankings = cargar_rankings("salidas")
candidatas = validar_diseno_comparativo(perfiles, vacantes, solicitudes, rankings)
exportar_plantilla_etiquetado(
    "datos/evaluacion/desarrollo/plantilla_etiquetado.csv", perfiles, vacantes, candidatas
)
```

## Comparación e interpretación

- **Precision@5** divide el número de etiquetas 2 del top 5 entre cinco. **DCG@5** pondera las ganancias lineales 0, 1 y 2 con el descuento `1/log2(posición + 1)`. **nDCG@5** divide por el DCG ideal construido con todas las candidatas etiquetadas. Si el ideal es cero, nDCG vale cero y el informe cuenta ese perfil.
- Compara los tres métodos por perfil y observa sus diferencias pareadas antes de interpretar la media por método. Cinco perfiles ofrecen evidencia exploratoria con poca diversidad. Cualquier afirmación de generalización requiere un conjunto independiente.
- Examina las candidatas que entran, salen, suben o bajan en la variante con requisitos. Separa los incumplimientos comprobados del estado `sin_evidencia`. La política puede elevar vacantes poco pertinentes por tener cero incumplimientos verificados. Con consenso, revisa las vacantes altamente pertinentes desplazadas y las de pertinencia cero favorecidas. Los puntajes de similitud ordenan candidatas dentro de cada método.

## Propuesta de evaluación independiente

Propón tres perfiles y veinte vacantes nuevos, con los mismos candidatos versionados por método. Esto implica 60 pares, 120 juicios iniciales y 60 consensos. Documenta procedencia, tipo de dato y permisos. Si se usan datos reales, verifica autorización y anonimización antes de distribuirlos.

Congela configuración, revisión del modelo, políticas, catálogo y resultados antes de observar las etiquetas humanas. Registra la huella del catálogo recuperable. TF-IDF puede ajustar su vocabulario e IDF sobre ese catálogo sin etiquetas. Seleccionar parámetros, campos o políticas a partir de los juicios sería ajuste supervisado y requeriría otro conjunto para evaluar la decisión. La recolección independiente queda pendiente.

## Acuerdos pendientes

- **Manuel y el equipo** deben acordar qué versiones entran en la instantánea recuperable y cómo interpretar la experiencia global frente a la experiencia específica del cargo.
- **Juan José y el equipo** deben definir qué evidencia de los requisitos mostrará la interfaz al explicar una recomendación. La presentación debe distinguir incumplimiento y `sin_evidencia`.
- **El equipo** debe asignar dos evaluadores y un tercer revisor, aprobar las fuentes del conjunto independiente y validar la ejecución en Linux o Colab.
