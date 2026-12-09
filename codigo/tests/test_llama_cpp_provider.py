"""Pruebas del transporte local, sin cargar pesos ni invocar Qwen3."""

import json
import sys
import threading
import time
import types
from pathlib import Path

import pytest

from app.clients.llama_cpp_provider import ProveedorLlamaCpp, _cache, motor_llm
from app.configuration.llama_cpp import ConfiguracionLlamaCpp
from app.exceptions.llm import ErrorLlamaCpp
from app.domain.contratos_lote import leer_json, validar_perfiles, validar_vacantes


@pytest.fixture(autouse=True)
def limpiar_cache():
    _cache.clear()
    yield
    _cache.clear()


def configurar(monkeypatch, tmp_path):
    ruta = tmp_path / "Qwen3-4B-Instruct-2507-Q4_K_M.gguf"
    ruta.write_bytes(b"GGUF")
    monkeypatch.setenv("CVERTEX_LLAMACPP_MODEL_PATH", str(ruta))
    return ruta


def test_seleccion_y_configuracion(monkeypatch, tmp_path):
    from app.service.asistente.llm import ProveedorOllama, crear_proveedor_asistente
    from app.service.entrevistas.entrevista_llm import ClienteOllama, crear_cliente_llm, seleccionar_motores

    configurar(monkeypatch, tmp_path)
    monkeypatch.delenv("CVERTEX_LLM_MOTOR", raising=False)
    assert motor_llm() == "llama_cpp"
    assert isinstance(crear_proveedor_asistente(), ProveedorLlamaCpp)
    assert isinstance(crear_cliente_llm(), ProveedorLlamaCpp)
    base = Path(__file__).resolve().parents[1] / "back-end" / "datos" / "sinteticos" / "recomendadores"
    perfil = validar_perfiles(leer_json(base / "perfiles.json"))[0]
    vacante = validar_vacantes(leer_json(base / "vacantes.json"))[0]
    generador, evaluador = seleccionar_motores("llm", perfil, vacante)
    assert isinstance(generador.cliente, ProveedorLlamaCpp)
    assert isinstance(evaluador.cliente, ProveedorLlamaCpp)
    monkeypatch.setenv("CVERTEX_LLM_MOTOR", "ollama")
    assert isinstance(crear_proveedor_asistente(), ProveedorOllama)
    assert isinstance(crear_cliente_llm(), ClienteOllama)
    monkeypatch.setenv("CVERTEX_LLM_MOTOR", "desconocido")
    with pytest.raises(ValueError, match="CVERTEX_LLM_MOTOR"):
        motor_llm()
    monkeypatch.delenv("CVERTEX_LLAMACPP_MODEL_PATH")
    with pytest.raises(ValueError, match="CVERTEX_LLAMACPP_MODEL_PATH"):
        ConfiguracionLlamaCpp.desde_entorno()


def test_carga_reutilizacion_y_json(monkeypatch, tmp_path):
    configurar(monkeypatch, tmp_path)
    instancias = []

    class LlamaFalsa:
        def __init__(self, **kwargs):
            self.kwargs = kwargs
            self.llamadas = []
            instancias.append(self)

        def create_chat_completion(self, **kwargs):
            self.llamadas.append(kwargs)
            return {"choices": [{"message": {"content": '{"estado":"respondida"}'}, "finish_reason": "stop"}]}

    monkeypatch.setitem(sys.modules, "llama_cpp", types.SimpleNamespace(Llama=LlamaFalsa))
    p1, p2 = ProveedorLlamaCpp(), ProveedorLlamaCpp()
    mensajes = [{"role": "system", "content": "Instrucción"}, {"role": "user", "content": "Contexto"}]
    esquema = {"type": "object", "properties": {"estado": {"type": "string"}}}
    assert json.loads(p1.generar(mensajes, esquema)) == {"estado": "respondida"}
    assert json.loads(p2.generar(mensajes, esquema)) == {"estado": "respondida"}
    assert len(instancias) == 1
    assert instancias[0].kwargs["n_gpu_layers"] == 0
    assert "chat_format" not in instancias[0].kwargs
    assert instancias[0].llamadas[0]["messages"] == mensajes
    assert instancias[0].llamadas[0]["response_format"] == {"type": "json_object", "schema": esquema}
    assert p1.version_modelo and p2.version_modelo


def test_configuracion_portatil_y_respaldo_cpu(monkeypatch, tmp_path):
    ruta = configurar(monkeypatch, tmp_path)
    monkeypatch.setenv("CVERTEX_LLAMACPP_DEVICE", "auto")
    monkeypatch.setenv("CVERTEX_LLAMACPP_GPU_LAYERS", "12")
    monkeypatch.setenv("CVERTEX_LLAMACPP_THREADS_BATCH", "6")
    monkeypatch.setenv("CVERTEX_LLAMACPP_BATCH", "256")
    monkeypatch.setenv("CVERTEX_LLAMACPP_UBATCH", "128")
    llamadas = []

    class LlamaFalsa:
        def __init__(self, **kwargs):
            llamadas.append(kwargs)
            if kwargs["n_gpu_layers"]:
                raise RuntimeError("GPU sin memoria")

    monkeypatch.setitem(sys.modules, "llama_cpp", types.SimpleNamespace(
        Llama=LlamaFalsa, llama_supports_gpu_offload=lambda: True))
    proveedor = ProveedorLlamaCpp()
    proveedor.comprobar_disponibilidad()
    assert [llamada["n_gpu_layers"] for llamada in llamadas] == [12, 0]
    assert llamadas[1]["n_threads_batch"] == 6
    assert llamadas[1]["n_batch"] == 256 and llamadas[1]["n_ubatch"] == 128
    assert proveedor.dispositivo_efectivo == "cpu"

    _cache.clear()
    config = ConfiguracionLlamaCpp(ruta, modo="gpu", capas_gpu=12)
    monkeypatch.setitem(sys.modules, "llama_cpp", types.SimpleNamespace(
        Llama=LlamaFalsa, llama_supports_gpu_offload=lambda: False))
    with pytest.raises(ErrorLlamaCpp) as error:
        ProveedorLlamaCpp(config).comprobar_disponibilidad()
    assert error.value.codigo == "gpu_no_disponible"


def test_modelo_ausente_y_error_inferencia(monkeypatch, tmp_path):
    ruta = tmp_path / "ausente.gguf"
    p = ProveedorLlamaCpp(ConfiguracionLlamaCpp(ruta))
    with pytest.raises(ErrorLlamaCpp, match="CVERTEX_LLAMACPP_MODEL_PATH") as error:
        p.comprobar_disponibilidad()
    assert error.value.codigo == "modelo_no_disponible"
    configurar(monkeypatch, tmp_path)

    class LlamaFalsa:
        def __init__(self, **kwargs):
            pass

        def create_chat_completion(self, **kwargs):
            raise RuntimeError("prompt exceeds n_ctx")

    monkeypatch.setitem(sys.modules, "llama_cpp", types.SimpleNamespace(Llama=LlamaFalsa))
    with pytest.raises(ErrorLlamaCpp) as error:
        ProveedorLlamaCpp().generar([], {})
    assert error.value.codigo == "contexto_llama_cpp"


def test_error_carga_y_generacion(monkeypatch, tmp_path):
    configurar(monkeypatch, tmp_path)

    class CargaFallida:
        def __init__(self, **kwargs):
            raise RuntimeError("GGUF incompatible")

    monkeypatch.setitem(sys.modules, "llama_cpp", types.SimpleNamespace(Llama=CargaFallida))
    with pytest.raises(ErrorLlamaCpp) as error:
        ProveedorLlamaCpp().comprobar_disponibilidad()
    assert error.value.codigo == "modelo_no_disponible"

    class GeneracionFallida:
        def __init__(self, **kwargs):
            pass

        def create_chat_completion(self, **kwargs):
            raise RuntimeError("error de inferencia")

    monkeypatch.setitem(sys.modules, "llama_cpp", types.SimpleNamespace(Llama=GeneracionFallida))
    with pytest.raises(ErrorLlamaCpp) as error:
        ProveedorLlamaCpp().generar([], {})
    assert error.value.codigo == "inferencia_llama_cpp"


def test_concurrencia_sobre_instancia_compartida(monkeypatch, tmp_path):
    configurar(monkeypatch, tmp_path)
    activas = 0
    simultaneas = []
    control = threading.Lock()

    class LlamaFalsa:
        def __init__(self, **kwargs):
            pass

        def create_chat_completion(self, **kwargs):
            nonlocal activas
            with control:
                activas += 1
                simultaneas.append(activas)
            time.sleep(0.03)
            with control:
                activas -= 1
            return {"choices": [{"message": {"content": "{}"}, "finish_reason": "stop"}]}

    monkeypatch.setitem(sys.modules, "llama_cpp", types.SimpleNamespace(Llama=LlamaFalsa))
    hilos = [threading.Thread(target=ProveedorLlamaCpp().generar, args=([], {})) for _ in range(4)]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join()
    assert max(simultaneas) == 1


def test_errores_compatibles_con_servicios(monkeypatch, tmp_path):
    from app.exceptions.asistente import ModeloAsistenteNoDisponible
    from app.exceptions.entrevista import EntrevistaModeloNoDisponible, EntrevistaInferenciaInvalida
    from app.service.asistente.llm import ProveedorLlamaCpp as ProveedorAsistenteLlamaCpp
    from app.service.entrevistas.servicio import _traducir_error

    ruta = tmp_path / "ausente.gguf"
    with pytest.raises(ModeloAsistenteNoDisponible):
        ProveedorAsistenteLlamaCpp(ConfiguracionLlamaCpp(ruta)).generar([], {})
    assert isinstance(_traducir_error(ErrorLlamaCpp("modelo_no_disponible", "ausente")), EntrevistaModeloNoDisponible)
    assert isinstance(_traducir_error(ErrorLlamaCpp("inferencia_llama_cpp", "fallo")), EntrevistaInferenciaInvalida)
