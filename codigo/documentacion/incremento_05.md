# Incremento 05 · Diagnóstico de entradas externas

El módulo lee perfiles y vacantes y devuelve un informe en memoria. Puede inspeccionar un contenedor CVertex 1.0.0, un objeto individual o una lista externa. El objeto y la lista se diagnostican con `contenedor_ausente`. La herramienta conserva los archivos y no genera un catálogo normalizado.

## Uso desde Python

```python
from app.service.recomendacion.entradas_externas import diagnosticar_archivo

informe = diagnosticar_archivo(
    "ruta/a/perfiles.json",
    "perfiles",
    conjunto="muestra_perfiles_01",
)

print(informe.formato, informe.cantidad_registros, informe.contrato_conforme)
print(informe.resumen())
for incidencia in informe.incidencias:
    print(incidencia.indice, incidencia.identificador, incidencia.version,
          incidencia.campo, incidencia.severidad, incidencia.codigo)
```

Usa `"vacantes"` para un catálogo de vacantes y `diagnosticar_documento` para una estructura JSON en memoria. Si dispones del contenedor de documentos de origen, pásalo como `documentos_entrada` en el diagnóstico de perfiles. El módulo comprueba que cada referencia declarada exista en ese lote. Sin él, la referencia se informa como pendiente de verificar.

`conjunto` es un nombre de trabajo opcional. Elige una etiqueta sin datos personales. Por defecto se usa el tipo de entrada y se omite la ruta original. Los índices empiezan en cero. El identificador del informe es un seudónimo secuencial del registro que se repite para el mismo ID dentro de un lote. El orden de entrada determina estos seudónimos. Las incidencias de todo el archivo llevan índice, identificador y versión nulos. El informe evita copiar valores de campos, URLs, mensajes crudos del lector y fragmentos de los textos.

## Cómo interpretar el informe

1. **Presencia.** El diagnóstico distingue campos ausentes, valores `null`, ceros, enteros positivos y valores de experiencia inválidos. Una referencia declarada o una frase localizada confirma qué existe en el JSON. Corroborarlo frente al documento original requiere evidencia externa.
2. **Estructura y clasificación.** La severidad `error` marca incumplimientos de contrato o de las referencias que se pudieron contrastar. Se reutilizan las reglas de CVertex y se reportan varios campos por fila. Un mismo ID puede coexistir con varias versiones. Una segunda aparición del mismo par ID y versión se marca como duplicada.
3. **Confiabilidad.** La severidad `advertencia` señala indicios heurísticos. La severidad `revision` solicita evidencia o una decisión humana. Un informe con `contrato_conforme=True` todavía puede contener estos hallazgos. La conformidad de contrato por sí sola no valida la extracción ni la pertinencia laboral.

## Comprobaciones y límites

- **Experiencia.** Los enteros a partir de 240 meses activan una alerta de revisión de unidad. Un cero acompañado de lenguaje de mínimo también activa una alerta cuando el patrón es reconocible. Un cero declarado y un valor desconocido permanecen separados. El módulo no calcula totales, no toma la fecha del sistema como corte y no extrae experiencia del texto de una oferta.
- **Periodos estructurados.** Se pueden incluir en un perfil externo mediante la lista auxiliar `periodos_laborales`. Cada elemento aporta `inicio` y `fin` como fechas ISO `YYYY-MM` o `YYYY-MM-DD`. Un mes se representa por su primer día y el extremo final queda excluido. Usa `fin: null` o `"presente"` en un periodo abierto y aporta `fecha_corte` en el mismo perfil si está confirmada. Con fechas comparables se advierten solapamientos. Un inicio abierto dentro de otro intervalo se señala como posible solapamiento hasta confirmar el corte. Estos campos auxiliares se inspeccionan sin incorporarlos al contrato compartido.
- **Habilidades y texto.** Una habilidad de más de ocho palabras o que comienza con ciertos verbos de acción puede ser un logro o una responsabilidad. El texto de educación o experiencia que use fórmulas de mínimo o cualificación puede contener requisitos de vacantes. Son patrones pequeños en español e inglés y admiten falsos positivos y omisiones. El módulo no infiere competencias ni cambia sus nombres.
- **Procedencia.** Se comprueban presencia y referencias disponibles. Confirmar permisos, vigencia, autenticidad, clasificación `real` o `ficticio` y veracidad del texto sigue siendo responsabilidad de quien prepara y revisa el lote. La herramienta no abre URLs ni lee el currículo original.

Las pruebas automatizadas usan entradas sintéticas. Para revisar entradas externas en el entorno local, proporciona un nombre de conjunto anónimo y comparte únicamente el resumen agregado cuando el destinatario no necesite las incidencias por fila.
