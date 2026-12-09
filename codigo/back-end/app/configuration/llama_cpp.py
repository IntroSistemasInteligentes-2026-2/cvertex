import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ConfiguracionLlamaCpp:
    ruta_modelo: Path
    num_ctx: int = 4096
    temperatura: float = 0.0
    num_predict: int = 1024
    hilos: int = 4
    capas_gpu: int = 0
    modo: str = "cpu"
    hilos_batch: int = 4
    batch: int = 512
    ubatch: int = 512

    @classmethod
    def desde_entorno(cls) -> "ConfiguracionLlamaCpp":
        ruta = os.getenv("CVERTEX_LLAMACPP_MODEL_PATH", "").strip()
        if not ruta:
            raise ValueError("Falta CVERTEX_LLAMACPP_MODEL_PATH con la ruta del archivo GGUF.")
        try:
            config = cls(
                ruta_modelo=Path(ruta).expanduser().resolve(),
                num_ctx=int(os.getenv("CVERTEX_LLAMACPP_CTX", "4096")),
                temperatura=float(os.getenv("CVERTEX_LLAMACPP_TEMPERATURE", "0")),
                num_predict=int(os.getenv("CVERTEX_LLAMACPP_MAX_TOKENS", "1024")),
                hilos=int(os.getenv("CVERTEX_LLAMACPP_THREADS", "4")),
                capas_gpu=int(os.getenv("CVERTEX_LLAMACPP_GPU_LAYERS", "0")),
                modo=os.getenv("CVERTEX_LLAMACPP_DEVICE", "cpu").strip().lower(),
                hilos_batch=int(os.getenv("CVERTEX_LLAMACPP_THREADS_BATCH", "4")),
                batch=int(os.getenv("CVERTEX_LLAMACPP_BATCH", "512")),
                ubatch=int(os.getenv("CVERTEX_LLAMACPP_UBATCH", "512")),
            )
        except ValueError as exc:
            raise ValueError("Los parámetros CVERTEX_LLAMACPP deben ser numéricos válidos.") from exc
        if (config.num_ctx < 512 or config.num_predict < 1 or config.hilos < 1
                or config.capas_gpu < 0 or not 0 <= config.temperatura <= 2
                or config.modo not in {"auto", "cpu", "gpu"} or config.hilos_batch < 1
                or config.batch < 1 or config.ubatch < 1 or config.ubatch > config.batch):
            raise ValueError("CVERTEX_LLAMACPP: contexto, tokens, hilos, temperatura o capas GPU fuera de rango.")
        return config
