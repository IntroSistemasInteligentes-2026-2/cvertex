# CVertex · Frontend

Puedes crear un perfil manual o completar el borrador a partir de un CV en PDF. Después de revisar los datos, usa **Descubrir oportunidades** para consultar el top 5. El borrador y la última versión del perfil se conservan en memoria durante la sesión del navegador.

## Ejecutar en local

Usa Node 22.12 o posterior de la serie 22, o Node 24 o posterior. Activa el entorno del proyecto Python 3.12 y ejecuta estos comandos desde la raíz del repositorio.

```powershell
python -m pip install -e ".[dev,backend]"
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Abre otra terminal en la raíz del repositorio para iniciar React.

```powershell
cd frontend
npm ci
npm run dev
```

React se abre en `http://127.0.0.1:5173`. El demostrador HTML sigue en `http://127.0.0.1:8000`. Vite redirige `/api/*` a FastAPI, retirando el prefijo `/api`. Para cambiar el origen del backend, define `CVERTEX_BACKEND_URL` antes de arrancar Vite.

Después de confirmar un perfil y obtener recomendaciones, cada vacante permite consultar el asistente o iniciar una entrevista textual o de voz. Las entrevistas existentes se recuperan con `/entrevistas/{id}`. Para voz instala también el grupo Python `voz`; Whisper usa pesos locales por defecto. La [guía de integración React](../documentacion/integracion_frontend_react.md) describe contratos, pruebas y limitaciones.

## Modelos locales

- Sigue la [instalación de Jobicy y E5 en un mismo entorno](../README.md#configurar-jobicy-y-e5-en-el-mismo-entorno) y apunta Vite a ese proceso FastAPI. El frontend valida el límite predeterminado de 10 MiB. FastAPI comprueba los límites de tamaño, páginas y texto.

FastAPI usa el PDF original de forma temporal para extraer texto y habilidades. El archivo se descarta al terminar la solicitud. **Resumen profesional breve** es una síntesis editable de hasta 500 caracteres. Al confirmar el perfil, FastAPI registra una declaración de texto (`origen="texto"`, `archivo_uri=null`). Los textos de trayectoria y formación se conservan en el borrador de la sesión. React muestra el origen de los datos durante la revisión y la versión del perfil confirmado para recomendaciones. Consulta la [representación del perfil en el MVP](../README.md#representación-del-perfil-en-el-mvp) para saber qué campos usa cada método.

## Modos de recomendaciones

**Oportunidades para mí** usa TF-IDF provisionalmente y deja el método y el modelo devueltos por FastAPI en los detalles. Para configurar el método estándar, define `VITE_CVERTEX_METODO_ESTANDAR` con `tfidf`, `embeddings` o `embeddings_con_requisitos` antes de iniciar Vite o generar el build. Los valores desconocidos usan TF-IDF.

Si eliges `embeddings` o `embeddings_con_requisitos` como método estándar y E5 no está disponible durante la primera confirmación, la interfaz muestra un error y conserva el borrador. **Espacio académico** requiere un perfil confirmado para habilitar el selector. El reintento conserva el método configurado.

**Espacio académico** está en `/academico`, con acceso desde el pie de página. Sus tres métodos se prueban sobre la última versión confirmada. Cambiar de método en ese espacio conserva el resultado del modo estándar. La ruta está disponible en la sesión del navegador y carece de controles de acceso.

Editar el perfil modifica el borrador. Las oportunidades y el análisis de ofertas usan la última versión confirmada. Después de añadir una habilidad, revísala y confirma el perfil para que se use al comprobar requisitos.

Las oportunidades del catálogo muestran cargo, ubicación, modalidad, experiencia mínima y requisitos según los datos disponibles en `/recomendaciones`. Para una oferta externa, el resultado incluye un extracto de la descripción pegada y permite consultar la descripción analizada completa.

## Verificar el flujo de perfil

- Ejecuta `npm run build` en `frontend/` para comprobar TypeScript y generar `dist/`.
- Con los dos servicios activos, crea un perfil de ejemplo con Python y SQL. Revisa sus datos y confirma que se muestran cinco tarjetas con el catálogo sintético predeterminado.
- Selecciona un PDF ficticio con texto. Añade las habilidades que correspondan, corrige los datos extraídos y revisa la captura antes de confirmar.
- En modo académico, cambia entre los tres métodos. Comprueba que la etiqueta y las tarjetas se actualizan a partir de la nueva ejecución.
- Edita los meses de experiencia y comprueba que el ranking muestra una versión nueva. Reenvía la misma declaración para comprobar que la versión se conserva.
- Desde la raíz ejecuta `python -m pytest` con los grupos `dev` y `backend` instalados para incluir las pruebas HTTP.

El proxy forma parte del servidor de desarrollo. Un despliegue de `dist/` necesita reescribir las rutas de React a `index.html` y dirigir `/api/*` al backend retirando ese prefijo.

## Analizar una oferta

En **Analizar una oferta**, pega una descripción, indica los requisitos que figuran en ella y revisa el borrador antes de comparar. React usa `POST /api/ofertas/analizar` con la referencia exacta del perfil confirmado. El borrador se conserva en memoria mientras la aplicación está abierta y se pierde al recargar. La comparación requiere E5 local y un perfil confirmado en el mismo proceso de FastAPI.

## Ampliaciones previstas

Asistente, chatbot, entrevistas textuales y voz ya están integrados en React. Quedan pendientes las oportunidades guardadas, la comparación histórica, la estabilización de inferencias reales y la validación de una respuesta oral coherente. Los perfiles, entrevistas y conversaciones tienen retención temporal configurable; el prototipo local no dispone de autenticación. La migración a otro motor LLM y el ajuste visual se abordarán por separado.
