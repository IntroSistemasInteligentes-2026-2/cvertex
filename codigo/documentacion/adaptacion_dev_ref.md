# Adaptación de `dev` a `dev-ref`

Trabajo en `feature/adaptacion-dev-ref`, iniciado en `origin/dev-ref` (`30753cb`), sin merge ni commit. Ancestro común: `15ecc6b`. `dev` añade `b6449ae` (recuperación de entrevistas) y `979f34d` (rendimiento); `dev-ref` añade `30753cb` (reestructuración). Los cambios locales previos de `dev` permanecen en otro worktree.

## Mapa arquitectónico

| Funcionalidad | `dev` | `dev-ref` | Diferencia y acción |
| --- | --- | --- | --- |
| API, DTO y contratos | `app/`, `src/cvertex/` | `back-end/app/controllers`, `domain`, `exceptions` | Se conservaron las rutas HTTP; contratos de lotes y excepciones están en `app`. Se añadió el metadato opcional `metodo_generacion`. |
| Recomendaciones y ofertas | `app/service/recomendacion`, `src/cvertex` | `back-end/app/service/recomendacion`, con módulos `_lote` | La implementación del equipo ya estaba presente. No se reemplazó; se actualizaron imports de pruebas a la nueva estructura. |
| Chatbot y fundamentación | `app/service/asistente` | `back-end/app/service/asistente` | Ya existían evidencias, historial, validación y temporalidad. Se trasladaron solo métricas de validación y tiempo del turno. |
| Entrevistas | `src/cvertex/entrevista_llm.py`, `app/service/entrevistas` | `back-end/app/service/entrevistas`, `useCase/gestionar_entrevista.py` | Se integró una regeneración controlada y respaldo con `GeneradorReglas`, pasando por el caso de uso y sus contratos. |
| Inferencia GGUF | `src/cvertex/llama_cpp_provider.py` | `back-end/app/clients/llama_cpp_provider.py` y `configuration/llama_cpp.py` | Métricas y selección CPU/auto/GPU se repartieron entre cliente y configuración existentes. |
| Voz y temporalidad | `src/cvertex/voz.py`, `app/service/voz`, repositorios | `back-end/app/service/voz`, `useCase/integrar_respuesta_voz.py`, repositorios | Ya estaban implementados. Se conservaron confirmación, control de revisión, expiración y protección de operaciones largas. |
| React | `frontend/src/features` | Las mismas funciones bajo `frontend/src/features` | Se añadió aviso del respaldo y se eligieron reglas por defecto para la demostración; Qwen3 sigue explícito. |
| Notebooks y pruebas | `cvertex.*` | `app.*` | Se actualizaron imports y rutas para la nueva ubicación del backend. |

La estructura de `dev-ref` separa contrato HTTP, dominio, cliente externo y caso de uso. No se copiaron directorios de `dev` ni se hizo merge global. Las recomendaciones, las rúbricas y los contratos de voz del equipo se mantuvieron.

## Comportamiento conservado

El flujo perfil → recomendación → vacante conserva método y versión seleccionados. El chatbot conserva evidencias verificadas, seguimiento y acceso a entrevistas evaluadas. La entrevista usa Qwen3 o reglas; si Qwen3 devuelve formato o contenido recuperable inválido, hace **una sola regeneración** y, si aún falla, utiliza el generador de reglas existente. El caso de uso valida el resultado y la vista marca `metodo_generacion="respaldo_reglas"`. No se usa respaldo ante ausencia del modelo o error de recursos. La interfaz muestra el método real. Voz sigue requiriendo transcripción confirmada y conserva TTS del navegador. Los repositorios mantienen caducidad, eliminación y revisiones condicionales.

El cliente GGUF conserva JSON restringido, caché de instancia y bloqueo. Ahora permite configurar hilos, batch, contexto, capas y CPU/auto/GPU; CPU sigue siendo opción universal. Registra carga, espera, tiempos y tokens sin contenido personal. El wheel CUDA para Windows con 0.3.21 no se verificó; la mejora medida en CPU está descrita en [optimización](optimizacion_llama_cpp.md).

## Compatibilidad comprobada y pendientes

Se ejecutaron **109 pruebas focalizadas y 10 subpruebas** de proveedor, entrevistas, chatbot y voz; **30** pruebas focalizadas de chatbot, voz y temporalidad (con solapamiento); y **3** de recomendaciones, ofertas y asistente, todas aprobadas con proveedores simulados. `npm run typecheck` y `npm run build` pasaron. Se comprobó además la **colección de 365 pruebas** tras adaptar imports, sin ejecutar la suite completa. Los notebooks 07 y 08 conservan JSON válido y rutas de importación `app.*`; no se ejecutaron inferencias ni notebooks completos.

Pendiente para la validación final: ejecutar la suite completa, probar los notebooks y todos los métodos E5 en el entorno nuevo, verificar instalación limpia del paquete y comprobar flujos reales con modelos locales. La rama `dev-ref` ya versionaba una base SQLite; se quitó **solo del índice** en la rama de adaptación y el archivo físico permanece. No se incorporaron modelos, registros ni audio nuevo.
