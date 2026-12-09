"""Transcripción STT aislada de las entrevistas y de la confirmación del usuario."""

from app.domain.transcripcion_interna_dto import ResultadoMotor, MotorSTT

from app.configuration.stt import ConfiguracionSTT

from app.exceptions.transcripcion import ErrorVoz

import json
import wave
from threading import Lock
from copy import deepcopy
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from app.exceptions.recomendacion import ErrorValidacion
from app.domain.contratos_lote import Registro, VERSION_ESQUEMA
from app.domain.contratos_voz import validar_transcripciones


class FasterWhisperMotor:
    """Adaptador de faster-whisper 1.2.1; importación y pesos son diferidos."""

    def __init__(self):
        self._modelo = None
        self._clave = None
        self._candado = Lock()

    def _obtener_modelo(self, modelo, *, device, compute_type, local_files_only):
        from faster_whisper import WhisperModel
        clave = (modelo, device, compute_type, local_files_only)
        with self._candado:
            if self._clave != clave:
                self._modelo = WhisperModel(
                    modelo, device=device, compute_type=compute_type,
                    local_files_only=local_files_only,
                )
                self._clave = clave
            return self._modelo

    def transcribir(self, audio: Path, configuracion: ConfiguracionSTT) -> ResultadoMotor:
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise ErrorVoz("dependencia_no_instalada", "Instala el grupo opcional [voz] en Python 3.12.") from exc
        try:
            modelo = self._obtener_modelo(
                configuracion.modelo,
                device=configuracion.dispositivo,
                compute_type=configuracion.tipo_computo,
                local_files_only=not configuracion.permitir_descarga,
            )
        except Exception as exc:
            if "compute type" in str(exc).lower() or "tipo de cómputo" in str(exc).lower():
                codigo = "configuracion_no_soportada"
            else:
                codigo = "modelo_no_disponible" if not configuracion.permitir_descarga else "error_carga_modelo"
            raise ErrorVoz(codigo, f"No se pudo cargar el modelo {configuracion.modelo}: {exc}") from exc
        try:
            segmentos, info = modelo.transcribe(
                str(audio),
                language=None if configuracion.idioma == "auto" else configuracion.idioma,
                beam_size=configuracion.beam_size,
            )
            # faster-whisper devuelve un generador: la inferencia ocurre al consumirlo.
            partes = [
                {"inicio": float(s.start), "fin": float(s.end), "texto": s.text.strip()}
                for s in segmentos if s.text.strip()
            ]
        except Exception as exc:
            raise ErrorVoz("error_transcripcion", f"No se pudo decodificar o transcribir el audio: {exc}") from exc
        return ResultadoMotor(partes, getattr(info, "duration", None), getattr(info, "language", None))


def _duracion_wav(audio: Path) -> float:
    try:
        with wave.open(str(audio), "rb") as archivo:
            if archivo.getnframes() == 0 or archivo.getframerate() == 0:
                raise ErrorVoz("audio_vacio", "El WAV no contiene muestras de audio.")
            return archivo.getnframes() / archivo.getframerate()
    except (wave.Error, EOFError, OSError) as exc:
        raise ErrorVoz("audio_invalido", "El WAV no se pudo leer.") from exc


class Transcriptor:
    def __init__(self, configuracion: ConfiguracionSTT | None = None, motor: MotorSTT | None = None):
        self.configuracion = configuracion or ConfiguracionSTT()
        self.motor = motor or FasterWhisperMotor()

    def transcribir(self, ruta_audio: str | Path) -> Registro:
        """Siempre devuelve un registro; un fallo no contiene texto confirmable."""
        audio = Path(ruta_audio)
        config = self.configuracion
        inicio = perf_counter()
        duracion = None
        idioma = config.idioma if config.idioma != "auto" else None
        origen_idioma = "configurado" if idioma is not None else None
        fallo: tuple[str, str] | None = None
        base = {
            "transcripcion_id": f"transcripcion_{uuid4().hex}",
            "audio_ref": str(audio),
            "texto_transcrito": None,
            "texto_final": None,
            "idioma": idioma,
            "origen_idioma": origen_idioma,
            "modelo": config.modelo,
            "dispositivo": config.dispositivo,
            "tipo_computo": config.tipo_computo,
            "estado_procesamiento": "fallida",
            "estado_confirmacion": "no_aplica",
            "segmentos": [],
            "duracion_audio_segundos": None,
            "tiempo_transcripcion_segundos": None,
            "advertencias": [],
            "error": None,
        }
        try:
            if not audio.is_file():
                raise ErrorVoz("archivo_inexistente", f"No existe el archivo de audio: {audio}")
            if audio.stat().st_size == 0:
                raise ErrorVoz("audio_vacio", "El archivo de audio está vacío.")
            if audio.suffix.lower() == ".wav":
                duracion = _duracion_wav(audio)
            resultado = self.motor.transcribir(audio, config)
            if type(resultado) is not ResultadoMotor:
                raise ErrorVoz("error_proveedor", "El motor devolvió un resultado inesperado.")
            partes = resultado.segmentos
            texto = " ".join(s["texto"].strip() for s in partes if isinstance(s, dict) and isinstance(s.get("texto"), str) and s["texto"].strip())
            if not texto:
                raise ErrorVoz("sin_voz", "No se reconoció voz ni texto utilizable en el audio.")
            base.update({
                "texto_transcrito": texto,
                "idioma": resultado.idioma_detectado if config.idioma == "auto" else config.idioma,
                "origen_idioma": "detectado" if config.idioma == "auto" else "configurado",
                "estado_procesamiento": "generada",
                "estado_confirmacion": "pendiente",
                "segmentos": partes,
                "duracion_audio_segundos": resultado.duracion_audio_segundos if resultado.duracion_audio_segundos is not None else duracion,
            })
            if base["duracion_audio_segundos"] is None:
                base["advertencias"].append("Duración del audio no disponible.")
            validar_transcripciones({"version_esquema": VERSION_ESQUEMA, "registros": [base]})
        except ErrorVoz as exc:
            fallo = exc.codigo, str(exc)
        except Exception as exc:
            fallo = "error_proveedor", f"Fallo al procesar el audio: {exc}"
        if fallo is not None:
            base.update({
                "texto_transcrito": None, "texto_final": None,
                "idioma": idioma, "origen_idioma": origen_idioma,
                "estado_procesamiento": "fallida", "estado_confirmacion": "no_aplica",
                "segmentos": [], "duracion_audio_segundos": duracion,
                "advertencias": [], "error": {"codigo": fallo[0], "detalle": fallo[1]},
            })
        base["tiempo_transcripcion_segundos"] = round(perf_counter() - inicio, 3)
        validar_transcripciones({"version_esquema": VERSION_ESQUEMA, "registros": [base]})
        return base


def confirmar_transcripcion(transcripcion: Registro, texto_corregido: str | None = None) -> Registro:
    """Acción explícita: confirma el texto automático o registra una corrección humana."""
    validar_transcripciones({"version_esquema": VERSION_ESQUEMA, "registros": [transcripcion]})
    if transcripcion["estado_procesamiento"] != "generada" or transcripcion["estado_confirmacion"] != "pendiente":
        raise ErrorVoz("confirmacion_no_permitida", "Solo se puede confirmar una transcripción generada y pendiente.")
    if texto_corregido is not None and (type(texto_corregido) is not str or not texto_corregido.strip()):
        raise ErrorVoz("correccion_invalida", "La corrección debe contener texto.")
    salida = deepcopy(transcripcion)
    final = texto_corregido.strip() if texto_corregido is not None else salida["texto_transcrito"]
    salida["texto_final"] = final
    salida["estado_confirmacion"] = "confirmada" if final == salida["texto_transcrito"] else "corregida"
    validar_transcripciones({"version_esquema": VERSION_ESQUEMA, "registros": [salida]})
    return salida


def exportar_transcripciones(ruta: str | Path, transcripciones: list[Registro]) -> Path:
    documento = {"version_esquema": VERSION_ESQUEMA, "registros": transcripciones}
    validar_transcripciones(documento)
    destino = Path(ruta)
    destino.parent.mkdir(parents=True, exist_ok=True)
    with destino.open("x", encoding="utf-8", newline="\n") as archivo:
        json.dump(documento, archivo, ensure_ascii=False, indent=2, allow_nan=False)
        archivo.write("\n")
    return destino
