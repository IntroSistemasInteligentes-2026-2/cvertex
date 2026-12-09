"""Transcribe audio temporal y vincula su confirmación a una entrevista SQLite."""

import os
import tempfile
from pathlib import Path
from threading import BoundedSemaphore
from uuid import uuid4

from app.exceptions.recomendacion import ErrorValidacion
from app.domain.contratos_entrevista import validar_respuestas_entrevista
from app.domain.contratos_voz import validar_transcripciones
from app.service.entrevistas.entrevista_texto import lote, validar_referencias_respuestas
from app.useCase.integrar_respuesta_voz import respuesta_desde_transcripcion, validar_vinculos_voz
from app.configuration.stt import ConfiguracionSTT
from app.exceptions.transcripcion import ErrorVoz
from app.service.voz.transcripcion import Transcriptor, confirmar_transcripcion

from app.exceptions.entrevista import (
    EntrevistaEnConflicto, EntrevistaInferenciaInvalida, EntrevistaInvalida,
    EntrevistaModeloNoDisponible, EntrevistaNoEncontrada,
)
from app.service.entrevistas.servicio import ServicioEntrevistas

MAX_AUDIO_BYTES = 10 * 1024 * 1024
MAX_AUDIO_SEGUNDOS = 60
FORMATOS = {
    ".wav": {"wav"}, ".webm": {"matroska", "webm"},
    ".ogg": {"ogg"}, ".mp3": {"mp3"}, ".m4a": {"mov", "mp4", "m4a"},
}
_inferencia = BoundedSemaphore(1)


def configuracion_web() -> ConfiguracionSTT:
    return ConfiguracionSTT(
        modelo=os.getenv("CVERTEX_WHISPER_MODELO", "base"),
        idioma="es", dispositivo="cpu", tipo_computo="int8",
        permitir_descarga=os.getenv("CVERTEX_WHISPER_PERMITIR_DESCARGA") == "1",
    )


def _validar_audio(ruta: Path, extension: str) -> float:
    """Decodifica muestras reales; no confía en extensión, MIME ni duración declarada."""
    try:
        import av
    except ImportError as exc:
        raise EntrevistaModeloNoDisponible("PyAV no está instalado; instala el grupo opcional de voz.") from exc
    try:
        with av.open(str(ruta)) as contenedor:
            nombres = set(contenedor.format.name.split(","))
            if not nombres.intersection(FORMATOS[extension]):
                raise EntrevistaInvalida("El contenido del audio no coincide con su formato.")
            pistas = [p for p in contenedor.streams if p.type == "audio"]
            if len(pistas) != 1:
                raise EntrevistaInvalida("El archivo debe contener una única pista de audio.")
            segundos = 0.0
            for cuadro in contenedor.decode(pistas[0]):
                if cuadro.sample_rate <= 0:
                    raise EntrevistaInvalida("El audio no tiene una frecuencia válida.")
                segundos += cuadro.samples / cuadro.sample_rate
                if segundos > MAX_AUDIO_SEGUNDOS:
                    raise EntrevistaInvalida("El audio supera los 60 segundos permitidos.")
            if segundos <= 0:
                raise EntrevistaInvalida("El archivo no contiene audio decodificable.")
            return segundos
    except EntrevistaInvalida:
        raise
    except (av.FFmpegError, ValueError, OSError) as exc:
        raise EntrevistaInvalida("El audio no se pudo decodificar.") from exc


class ServicioVoz:
    def __init__(self, entrevistas: ServicioEntrevistas, transcriptor: Transcriptor | None = None):
        self.entrevistas = entrevistas
        self.transcriptor = transcriptor or Transcriptor(configuracion_web())

    def _sesion_pregunta(self, entrevista_id: str, pregunta_id: str):
        sesion, revision = self.entrevistas._obtener(entrevista_id)
        if sesion["solicitud"]["modalidad_respuesta"] != "voz":
            raise EntrevistaEnConflicto("Esta entrevista no se inició en modalidad de voz.")
        if pregunta_id not in {p["pregunta_id"] for p in sesion["entrevista"]["preguntas"]}:
            raise EntrevistaInvalida("La pregunta no pertenece a esta entrevista.")
        if sesion["entrevista"]["estado"] == "finalizada":
            raise EntrevistaEnConflicto("La entrevista ya está finalizada.")
        return sesion, revision

    def transcribir(self, entrevista_id: str, pregunta_id: str, archivo) -> dict:
        sesion, _ = self._sesion_pregunta(entrevista_id, pregunta_id)
        if any(r["pregunta_id"] == pregunta_id for r in sesion["respuestas"]):
            raise EntrevistaEnConflicto("La pregunta ya tiene una respuesta.")
        extension = Path(archivo.filename or "").suffix.lower()
        if extension not in FORMATOS:
            raise EntrevistaInvalida("Formato de audio no admitido; usa WAV, WebM, OGG, MP3 o M4A.")
        if archivo.size is not None and archivo.size > MAX_AUDIO_BYTES:
            raise EntrevistaInvalida("El audio supera los 10 MiB permitidos.")
        if not _inferencia.acquire(blocking=False):
            raise EntrevistaEnConflicto("Hay una transcripción en curso; intenta después.")
        protegida = False
        try:
            self.entrevistas.repositorio.proteger(entrevista_id)
            protegida = True
            with tempfile.TemporaryDirectory(prefix="cvertex_voz_") as temporal:
                ruta = Path(temporal) / ("entrada" + extension)
                total = 0
                with ruta.open("wb") as destino:
                    while bloque := archivo.file.read(1024 * 1024):
                        total += len(bloque)
                        if total > MAX_AUDIO_BYTES:
                            raise EntrevistaInvalida("El audio supera los 10 MiB permitidos.")
                        destino.write(bloque)
                if total == 0:
                    raise EntrevistaInvalida("El audio está vacío.")
                duracion = _validar_audio(ruta, extension)
                transcripcion = self.transcriptor.transcribir(ruta)
                validar_transcripciones(lote([transcripcion]))
            if transcripcion["estado_procesamiento"] != "generada":
                codigo = (transcripcion.get("error") or {}).get("codigo", "error_transcripcion")
                if codigo in {"modelo_no_disponible", "dependencia_no_instalada", "error_carga_modelo"}:
                    raise EntrevistaModeloNoDisponible("Whisper o sus pesos locales no están disponibles.")
                if codigo == "sin_voz":
                    raise EntrevistaInvalida("No se reconoció voz en el audio.")
                raise EntrevistaInferenciaInvalida("No se pudo transcribir el audio.")
            if transcripcion["duracion_audio_segundos"] is not None and transcripcion["duracion_audio_segundos"] > MAX_AUDIO_SEGUNDOS:
                raise EntrevistaInvalida("El audio supera los 60 segundos permitidos.")
            transcripcion["audio_ref"] = f"audio_temporal_{uuid4().hex}"
            transcripcion["duracion_audio_segundos"] = duracion
            validar_transcripciones(lote([transcripcion]))
            # Releer tras Whisper y, si hay una carrera entre lectura y UPDATE,
            # reintentar solo la escritura sobre la revisión nueva (sin reinferir).
            for intento in range(2):
                sesion, revision = self._sesion_pregunta(entrevista_id, pregunta_id)
                if any(r["pregunta_id"] == pregunta_id for r in sesion["respuestas"]):
                    raise EntrevistaEnConflicto("La pregunta ya tiene una respuesta.")
                if any(v["transcripcion"]["transcripcion_id"] == transcripcion["transcripcion_id"]
                       for v in sesion.get("transcripciones", [])):
                    raise EntrevistaInferenciaInvalida("El transcriptor generó un identificador repetido.")
                vinculo = {"pregunta_id": pregunta_id, "transcripcion": transcripcion}
                sesion.setdefault("transcripciones", []).append(vinculo)
                try:
                    self.entrevistas.repositorio.actualizar(sesion, revision)
                except EntrevistaEnConflicto:
                    if intento == 0:
                        continue
                    raise
                return vinculo
        except ErrorVoz as exc:
            if exc.codigo in {"modelo_no_disponible", "dependencia_no_instalada", "error_carga_modelo"}:
                raise EntrevistaModeloNoDisponible("Whisper o sus pesos locales no están disponibles.") from exc
            raise EntrevistaInferenciaInvalida("No se pudo transcribir el audio.") from exc
        except ErrorValidacion as exc:
            raise EntrevistaInferenciaInvalida(f"El transcriptor devolvió datos fuera de contrato ({exc.codigo}).") from exc
        finally:
            try:
                if protegida:
                    self.entrevistas.repositorio.liberar(entrevista_id)
            finally:
                _inferencia.release()

    def consultar(self, entrevista_id: str, transcripcion_id: str) -> dict:
        sesion, _ = self.entrevistas._obtener(entrevista_id)
        encontrado = next((v for v in sesion.get("transcripciones", [])
                           if v["transcripcion"]["transcripcion_id"] == transcripcion_id), None)
        if encontrado is None:
            raise EntrevistaNoEncontrada("Transcripción inexistente para esta entrevista.")
        try:
            validar_transcripciones(lote([encontrado["transcripcion"]]))
        except ErrorValidacion as exc:
            raise EntrevistaInferenciaInvalida("La transcripción guardada no cumple el contrato.") from exc
        return encontrado

    def confirmar(self, entrevista_id: str, transcripcion_id: str, texto_final: str) -> dict:
        sesion, revision = self.entrevistas._obtener(entrevista_id)
        vinculo = next((v for v in sesion.get("transcripciones", [])
                        if v["transcripcion"]["transcripcion_id"] == transcripcion_id), None)
        if vinculo is None:
            raise EntrevistaNoEncontrada("Transcripción inexistente para esta entrevista.")
        pregunta_id = vinculo["pregunta_id"]
        if sesion["solicitud"]["modalidad_respuesta"] != "voz" or pregunta_id not in {
                p["pregunta_id"] for p in sesion["entrevista"]["preguntas"]}:
            raise EntrevistaInvalida("La transcripción no corresponde a una pregunta de voz válida.")
        previa = next((r for r in sesion["respuestas"] if r["pregunta_id"] == pregunta_id), None)
        original = vinculo["transcripcion"]
        if original["estado_confirmacion"] != "pendiente":
            if (previa is not None and previa["transcripcion_id"] == transcripcion_id
                    and previa["texto_respuesta"] == texto_final.strip() == original["texto_final"]):
                return {"transcripcion": vinculo, "entrevista": self.entrevistas._vista(sesion)}
            raise EntrevistaEnConflicto("La transcripción ya fue confirmada con otro texto.")
        if sesion["entrevista"]["estado"] == "finalizada":
            raise EntrevistaEnConflicto("La entrevista ya está finalizada.")
        if previa is not None:
            raise EntrevistaEnConflicto("La pregunta ya tiene una respuesta.")
        try:
            confirmada = confirmar_transcripcion(original, texto_final)
            transcripciones = [confirmada if v is vinculo else v["transcripcion"]
                               for v in sesion["transcripciones"]]
            respuesta = respuesta_desde_transcripcion(
                confirmada, transcripciones, sesion["entrevista"], pregunta_id,
                f"respuesta_web_{uuid4().hex}",
            )
            vinculo["transcripcion"] = confirmada
            sesion["respuestas"].append(respuesta)
            validar_respuestas_entrevista(lote(sesion["respuestas"]))
            validar_referencias_respuestas(sesion["respuestas"], [sesion["entrevista"]])
            validar_vinculos_voz(sesion["respuestas"], transcripciones, [sesion["entrevista"]])
        except ErrorVoz as exc:
            raise EntrevistaInvalida("El texto confirmado no es válido.") from exc
        except ErrorValidacion as exc:
            raise EntrevistaInvalida(f"La vinculación de voz no es válida ({exc.codigo}).") from exc
        sesion["resumen"] = None
        sesion["entrevista"]["estado"] = "en_curso"
        self.entrevistas.repositorio.actualizar(sesion, revision)
        return {"transcripcion": vinculo, "entrevista": self.entrevistas._vista(sesion)}
