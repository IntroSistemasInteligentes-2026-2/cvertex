import os
from dataclasses import dataclass


MODELO_PREDETERMINADO = "qwen3:4b-instruct-2507-q4_K_M"


@dataclass(frozen=True)
class ConfiguracionOllama:
    url_base: str = "http://127.0.0.1:11434"
    modelo: str = MODELO_PREDETERMINADO
    timeout_segundos: int = 300
    temperatura: float = 0
    num_ctx: int = 4096
    num_predict: int = 1024

    @classmethod
    def desde_entorno(cls) -> "ConfiguracionOllama":
        timeout = int(os.getenv("CVERTEX_OLLAMA_TIMEOUT", "300"))
        if not 1 <= timeout <= 3600:
            raise ValueError("CVERTEX_OLLAMA_TIMEOUT debe estar entre 1 y 3600 segundos.")
        return cls(
            url_base=os.getenv("CVERTEX_OLLAMA_URL", cls.url_base),
            modelo=os.getenv("CVERTEX_OLLAMA_MODELO", MODELO_PREDETERMINADO),
            timeout_segundos=timeout,
        )
