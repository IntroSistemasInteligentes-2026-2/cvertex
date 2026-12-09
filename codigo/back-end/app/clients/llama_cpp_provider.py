"""Transporte local GGUF compartido por asistente, chatbot y entrevistas."""

import logging
import os
from pathlib import Path
from threading import Lock
from time import perf_counter

from app.configuration.llama_cpp import ConfiguracionLlamaCpp
from app.exceptions.llm import ErrorLlamaCpp

log = logging.getLogger(__name__)


def motor_llm() -> str:
    motor = os.getenv("CVERTEX_LLM_MOTOR", "llama_cpp").strip().lower()
    if motor not in {"llama_cpp", "ollama"}:
        raise ValueError("CVERTEX_LLM_MOTOR debe ser llama_cpp u ollama.")
    return motor


_cache: dict[ConfiguracionLlamaCpp, tuple[object, Lock, str]] = {}
_cache_lock = Lock()


class ProveedorLlamaCpp:
    """Carga diferida y una única inferencia simultánea por instancia compartida."""

    def __init__(self, configuracion: ConfiguracionLlamaCpp | None = None):
        self.configuracion = configuracion or ConfiguracionLlamaCpp.desde_entorno()
        self.modelo = self.configuracion.ruta_modelo.name
        self.version_modelo: str | None = None
        self.dispositivo_efectivo = "cpu"

    def _instancia(self):
        config = self.configuracion
        ruta = config.ruta_modelo
        if not ruta.is_file():
            raise ErrorLlamaCpp("modelo_no_disponible", f"No existe el GGUF en {ruta}; configure CVERTEX_LLAMACPP_MODEL_PATH.")
        with _cache_lock:
            compartida = _cache.get(config)
            if compartida is None:
                try:
                    import llama_cpp
                    from llama_cpp import Llama
                except ImportError as exc:
                    raise ErrorLlamaCpp("modelo_no_disponible", "Falta llama-cpp-python; instale el extra llamacpp.") from exc
                try:
                    usar_gpu = False
                    gpu_disponible = bool(getattr(llama_cpp, "llama_supports_gpu_offload", lambda: False)())
                    if config.modo == "gpu" and (not gpu_disponible or config.capas_gpu == 0):
                        raise ErrorLlamaCpp("gpu_no_disponible", "El backend llama-cpp-python no admite descarga GPU.")
                    usar_gpu = config.modo != "cpu" and gpu_disponible and config.capas_gpu > 0
                    if config.modo == "auto" and not usar_gpu:
                        log.warning("llama_cpp dispositivo=cpu motivo=gpu_no_disponible_o_capas_cero")
                    # Sin chat_format: la librería usa la plantilla de los metadatos GGUF.
                    inicio_carga = perf_counter()
                    instancia = Llama(
                        model_path=str(ruta), n_ctx=config.num_ctx,
                        n_threads=config.hilos, n_threads_batch=config.hilos_batch,
                        n_batch=config.batch, n_ubatch=config.ubatch,
                        n_gpu_layers=config.capas_gpu if usar_gpu else 0,
                        verbose=False,
                    )
                    log.info("llama_cpp carga_segundos=%.3f dispositivo=%s", perf_counter() - inicio_carga,
                             "gpu" if usar_gpu else "cpu")
                except ErrorLlamaCpp:
                    raise
                except Exception as exc:
                    if config.modo == "auto" and usar_gpu:
                        log.warning("llama_cpp dispositivo=cpu motivo=fallo_inicializacion_gpu tipo=%s", type(exc).__name__)
                        inicio_carga = perf_counter()
                        try:
                            instancia = Llama(model_path=str(ruta), n_ctx=config.num_ctx,
                                             n_threads=config.hilos, n_threads_batch=config.hilos_batch,
                                             n_batch=config.batch, n_ubatch=config.ubatch,
                                             n_gpu_layers=0, verbose=False)
                        except Exception as cpu_exc:
                            raise ErrorLlamaCpp("modelo_no_disponible", "No se pudo cargar el GGUF en CPU.") from cpu_exc
                        log.info("llama_cpp carga_segundos=%.3f dispositivo=cpu", perf_counter() - inicio_carga)
                        usar_gpu = False
                    else:
                        raise ErrorLlamaCpp("modelo_no_disponible", f"No se pudo cargar el GGUF en {ruta}: {exc}") from exc
                compartida = (instancia, Lock(), "gpu" if usar_gpu else "cpu")
                _cache[config] = compartida
        self.dispositivo_efectivo = compartida[2]
        stat = ruta.stat()
        self.version_modelo = f"{stat.st_size}:{stat.st_mtime_ns}"
        return compartida

    def comprobar_disponibilidad(self) -> str:
        self._instancia()
        return self.version_modelo

    def generar(self, mensajes: list[dict[str, str]], esquema: dict) -> str:
        inicio_total = perf_counter()
        instancia, bloqueo, _ = self._instancia()
        try:
            inicio_espera = perf_counter()
            with bloqueo:
                espera = perf_counter() - inicio_espera
                if hasattr(instancia, "_ctx"):
                    from llama_cpp import llama_cpp
                if hasattr(instancia, "_ctx"):
                    llama_cpp.llama_perf_context_reset(instancia._ctx.ctx)
                respuesta = instancia.create_chat_completion(
                    messages=mensajes,
                    response_format={"type": "json_object", "schema": esquema},
                    temperature=self.configuracion.temperatura,
                    max_tokens=self.configuracion.num_predict,
                )
                tiempo_inferencia = perf_counter() - inicio_espera - espera
                perf = (llama_cpp.llama_perf_context(instancia._ctx.ctx)
                        if hasattr(instancia, "_ctx") else None)
        except Exception as exc:
            detalle = str(exc).lower()
            codigo = "contexto_llama_cpp" if any(x in detalle for x in ("n_ctx", "context", "token limit")) else "inferencia_llama_cpp"
            raise ErrorLlamaCpp(codigo, f"Falló la inferencia local: {exc}") from exc
        try:
            salida = respuesta["choices"][0]
            contenido = salida["message"]["content"]
            motivo = salida.get("finish_reason")
            uso = respuesta.get("usage") or {}
            prompt_s = perf.t_p_eval_ms / 1000 if perf else None
            gen_s = perf.t_eval_ms / 1000 if perf else None
            salida_tokens = uso.get("completion_tokens")
            log.info("llama_cpp dispositivo=%s espera_s=%.3f prompt_tokens=%s prompt_s=%s "
                     "grafo_reutilizado=%s salida_tokens=%s generacion_s=%s tokens_s=%s inferencia_s=%.3f "
                     "total_s=%.3f terminacion=%s", self.dispositivo_efectivo, espera,
                     uso.get("prompt_tokens"), prompt_s, perf.n_reused if perf else None,
                     salida_tokens, gen_s, round(salida_tokens / gen_s, 2) if gen_s and salida_tokens else None,
                     tiempo_inferencia, perf_counter() - inicio_total, motivo)
            if motivo == "length":
                raise ErrorLlamaCpp("salida_truncada_llama_cpp", "La respuesta alcanzó el límite de tokens de salida.")
            if not isinstance(contenido, str) or not contenido.strip():
                raise KeyError("content")
        except (KeyError, IndexError, TypeError) as exc:
            raise ErrorLlamaCpp("inferencia_llama_cpp", "llama-cpp-python devolvió una respuesta incompleta.") from exc
        return contenido
