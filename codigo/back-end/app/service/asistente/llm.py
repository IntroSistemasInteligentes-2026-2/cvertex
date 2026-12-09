"""Transporte Ollama genérico para el asistente, sin dependencia de entrevistas."""

import json
import os
from dataclasses import dataclass
from typing import Protocol
from urllib import error, request

from app.exceptions.llm import ErrorLlamaCpp
from app.clients.llama_cpp_provider import ProveedorLlamaCpp as TransporteLlamaCpp, motor_llm

from app.exceptions.asistente import (
    InferenciaAsistenteInvalida,
    ModeloAsistenteNoDisponible,
    TiempoAsistenteAgotado,
)

MODELO_ASISTENTE = "qwen3:4b-instruct-2507-q4_K_M"


class ProveedorAsistente(Protocol):
    modelo: str
    version_modelo: str | None

    def generar(self, mensajes: list[dict[str, str]], esquema: dict) -> str: ...


@dataclass(frozen=True)
class ConfiguracionAsistenteOllama:
    url_base: str = "http://127.0.0.1:11434"
    modelo: str = MODELO_ASISTENTE
    timeout_segundos: int = 180
    temperatura: float = 0.0
    num_ctx: int = 4096
    num_predict: int = 1024

    @classmethod
    def desde_entorno(cls) -> "ConfiguracionAsistenteOllama":
        timeout = int(os.getenv("CVERTEX_OLLAMA_TIMEOUT", "180"))
        if not 1 <= timeout <= 3600:
            raise ValueError("CVERTEX_OLLAMA_TIMEOUT debe estar entre 1 y 3600 segundos.")
        return cls(
            url_base=os.getenv("CVERTEX_OLLAMA_URL", cls.url_base),
            modelo=os.getenv("CVERTEX_OLLAMA_MODELO", MODELO_ASISTENTE),
            timeout_segundos=timeout,
        )


class ProveedorOllama:
    def __init__(self, configuracion: ConfiguracionAsistenteOllama | None = None):
        self.configuracion = configuracion or ConfiguracionAsistenteOllama.desde_entorno()
        self.modelo = self.configuracion.modelo
        self.version_modelo: str | None = None

    def _pedir(self, ruta: str, datos: dict | None = None) -> dict:
        cuerpo = json.dumps(datos, ensure_ascii=False).encode("utf-8") if datos is not None else None
        peticion = request.Request(
            self.configuracion.url_base.rstrip("/") + ruta,
            data=cuerpo, headers={"Content-Type": "application/json"},
        )
        try:
            with request.urlopen(peticion, timeout=self.configuracion.timeout_segundos) as respuesta:
                resultado = json.load(respuesta)
        except error.HTTPError as exc:
            if exc.code == 404:
                raise ModeloAsistenteNoDisponible("El modelo Qwen3 configurado no está instalado en Ollama.") from exc
            raise ModeloAsistenteNoDisponible(f"Ollama devolvió HTTP {exc.code}.") from exc
        except (TimeoutError, error.URLError) as exc:
            if isinstance(exc, TimeoutError) or "timed out" in str(exc).lower():
                raise TiempoAsistenteAgotado("La inferencia de Ollama agotó el tiempo de espera.") from exc
            raise ModeloAsistenteNoDisponible("No se pudo contactar Ollama.") from exc
        except (OSError, ValueError, UnicodeError) as exc:
            raise InferenciaAsistenteInvalida("Ollama devolvió una respuesta ilegible.") from exc
        if type(resultado) is not dict:
            raise InferenciaAsistenteInvalida("Ollama devolvió un objeto de respuesta inválido.")
        return resultado

    def generar(self, mensajes: list[dict[str, str]], esquema: dict) -> str:
        modelos = self._pedir("/api/tags").get("models")
        if type(modelos) is not list:
            raise InferenciaAsistenteInvalida("Ollama no devolvió la lista de modelos.")
        instalado = next((m for m in modelos if type(m) is dict and m.get("name") == self.modelo), None)
        if instalado is None:
            raise ModeloAsistenteNoDisponible("El modelo Qwen3 configurado no está instalado en Ollama.")
        self.version_modelo = instalado.get("digest") if type(instalado.get("digest")) is str else None
        salida = self._pedir("/api/chat", {
            "model": self.modelo, "stream": False, "format": esquema, "messages": mensajes,
            "options": {
                "temperature": self.configuracion.temperatura,
                "num_ctx": self.configuracion.num_ctx,
                "num_predict": self.configuracion.num_predict,
            },
        })
        contenido = salida.get("message", {}).get("content") if type(salida.get("message")) is dict else None
        if type(contenido) is not str or not contenido.strip():
            raise InferenciaAsistenteInvalida("Ollama no devolvió contenido de respuesta.")
        return contenido


class ProveedorLlamaCpp(TransporteLlamaCpp):
    def generar(self, mensajes: list[dict[str, str]], esquema: dict) -> str:
        try:
            return super().generar(mensajes, esquema)
        except ErrorLlamaCpp as exc:
            if exc.codigo in {"modelo_no_disponible", "gpu_no_disponible"}:
                raise ModeloAsistenteNoDisponible(str(exc)) from exc
            raise InferenciaAsistenteInvalida(str(exc)) from exc


def crear_proveedor_asistente() -> ProveedorAsistente:
    try:
        return ProveedorOllama() if motor_llm() == "ollama" else ProveedorLlamaCpp()
    except ValueError as exc:
        raise ModeloAsistenteNoDisponible(str(exc)) from exc
