"""Pruebas de STT y contrato sin pesos, Internet, Ollama ni GPU."""

import json
import tempfile
import types
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

from app.domain.contratos_lote import ErrorValidacion, leer_json
from app.domain.contratos_voz import validar_transcripciones
from app.service.voz.transcripcion import (
    ConfiguracionSTT, ErrorVoz, FasterWhisperMotor, ResultadoMotor, Transcriptor,
    confirmar_transcripcion, exportar_transcripciones,
)


class MotorFalso:
    def __init__(self, resultado=None, error=None):
        self.resultado = resultado
        self.error = error
        self.llamadas = []

    def transcribir(self, audio, configuracion):
        self.llamadas.append((audio, configuracion))
        if self.error:
            raise self.error
        return self.resultado


class VozTest(unittest.TestCase):
    def setUp(self):
        self.temporal = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporal.cleanup)
        self.raiz = Path(self.temporal.name)
        self.audio = self.raiz / "prueba.wav"
        with wave.open(str(self.audio), "wb") as archivo:
            archivo.setnchannels(1)
            archivo.setsampwidth(2)
            archivo.setframerate(16000)
            archivo.writeframes(b"\x00\x00" * 8000)
        self.resultado = ResultadoMotor(
            [{"inicio": 0.1, "fin": 0.4, "texto": "Hola, esta es una prueba."}],
            duracion_audio_segundos=0.5,
            idioma_detectado="es",
        )

    def transcripcion(self):
        return Transcriptor(motor=MotorFalso(self.resultado)).transcribir(self.audio)

    def test_exito_simulado_queda_pendiente_de_confirmacion(self):
        motor = MotorFalso(self.resultado)
        registro = Transcriptor(motor=motor).transcribir(self.audio)
        self.assertEqual(registro["estado_procesamiento"], "generada")
        self.assertEqual(registro["estado_confirmacion"], "pendiente")
        self.assertIsNone(registro["texto_final"])
        self.assertEqual(registro["texto_transcrito"], "Hola, esta es una prueba.")
        self.assertEqual((registro["idioma"], registro["origen_idioma"]), ("es", "configurado"))
        self.assertEqual((registro["modelo"], registro["dispositivo"], registro["tipo_computo"]), ("base", "cpu", "int8"))
        self.assertEqual(registro["duracion_audio_segundos"], 0.5)
        self.assertGreaterEqual(registro["tiempo_transcripcion_segundos"], 0)
        self.assertEqual(motor.llamadas[0][0], self.audio)
        validar_transcripciones({"version_esquema": "1.0.0", "registros": [registro]})

    def test_archivo_inexistente_vacio_y_wav_corrupto(self):
        motor = MotorFalso(self.resultado)
        transcriptor = Transcriptor(motor=motor)
        ausente = transcriptor.transcribir(self.raiz / "ausente.wav")
        self.assertEqual(ausente["error"]["codigo"], "archivo_inexistente")
        vacio = self.raiz / "vacio.wav"
        vacio.write_bytes(b"")
        self.assertEqual(transcriptor.transcribir(vacio)["error"]["codigo"], "audio_vacio")
        corrupto = self.raiz / "corrupto.wav"
        corrupto.write_bytes(b"contenido no wav")
        self.assertEqual(transcriptor.transcribir(corrupto)["error"]["codigo"], "audio_invalido")
        self.assertEqual(motor.llamadas, [])

    def test_sin_voz_o_texto_no_produce_respuesta_utilizable(self):
        for segmentos in ([], [{"inicio": 0.0, "fin": 0.2, "texto": "   "}]):
            registro = Transcriptor(motor=MotorFalso(ResultadoMotor(segmentos, 0.5, "es"))).transcribir(self.audio)
            self.assertEqual(registro["error"]["codigo"], "sin_voz")
            self.assertIsNone(registro["texto_transcrito"])
            self.assertIsNone(registro["texto_final"])
            self.assertEqual(registro["estado_confirmacion"], "no_aplica")

    def test_idioma_detectado_y_configuracion_no_soportada(self):
        registro = Transcriptor(
            ConfiguracionSTT(idioma="auto", tipo_computo="float32"), MotorFalso(self.resultado)
        ).transcribir(self.audio)
        self.assertEqual((registro["idioma"], registro["origen_idioma"]), ("es", "detectado"))
        self.assertEqual(registro["tipo_computo"], "float32")
        for opciones, codigo in (
            ({"idioma": "zz"}, "idioma_no_soportado"),
            ({"modelo": "base.en"}, "modelo_no_soportado"),
            ({"dispositivo": "cuda"}, "configuracion_no_soportada"),
            ({"tipo_computo": "float16"}, "configuracion_no_soportada"),
        ):
            with self.subTest(opciones=opciones), self.assertRaises(ErrorVoz) as contexto:
                ConfiguracionSTT(**opciones)
            self.assertEqual(contexto.exception.codigo, codigo)

    def test_contrato_rechaza_estados_y_segmentos_incompatibles(self):
        correcto = self.transcripcion()
        cambios = [
            ({"texto_final": "texto no aprobado"}, "confirmacion_invalida"),
            ({"estado_confirmacion": "confirmada"}, "confirmacion_invalida"),
            ({"segmentos": [{"inicio": 1.0, "fin": 0.5, "texto": "hola"}]}, "segmento_invalido"),
            ({"segmentos": [{"inicio": 0.3, "fin": 0.4, "texto": "hola"}, {"inicio": 0.1, "fin": 0.2, "texto": "mundo"}]}, "segmento_invalido"),
            ({"texto_transcrito": "texto inventado"}, "texto_incompatible"),
            ({"estado_procesamiento": "fallida"}, "estado_incompatible"),
        ]
        for cambio, codigo in cambios:
            with self.subTest(cambio=cambio), self.assertRaises(ErrorValidacion) as contexto:
                validar_transcripciones({"version_esquema": "1.0.0", "registros": [{**correcto, **cambio}]})
            self.assertEqual(contexto.exception.codigo, codigo)

    def test_identificadores_unicos_y_version_del_contenedor(self):
        primera, segunda = self.transcripcion(), self.transcripcion()
        self.assertNotEqual(primera["transcripcion_id"], segunda["transcripcion_id"])
        validar_transcripciones({"version_esquema": "1.0.0", "registros": [primera, segunda]})
        with self.assertRaises(ErrorValidacion) as contexto:
            validar_transcripciones({"version_esquema": "1.0.0", "registros": [primera, primera]})
        self.assertEqual(contexto.exception.codigo, "duplicado")
        with self.assertRaises(ErrorValidacion) as contexto:
            validar_transcripciones({"version_esquema": "2.0.0", "registros": [primera]})
        self.assertEqual(contexto.exception.codigo, "version_esquema_no_admitida")

    def test_confirmacion_y_correccion_son_explicitas(self):
        original = self.transcripcion()
        confirmada = confirmar_transcripcion(original)
        corregida = confirmar_transcripcion(original, "Hola, esta es una prueba corregida.")
        self.assertEqual((confirmada["estado_confirmacion"], confirmada["texto_final"]), ("confirmada", original["texto_transcrito"]))
        self.assertEqual((corregida["estado_confirmacion"], corregida["texto_final"]), ("corregida", "Hola, esta es una prueba corregida."))
        self.assertEqual(original["estado_confirmacion"], "pendiente")
        with self.assertRaises(ErrorVoz):
            confirmar_transcripcion(confirmada)
        with self.assertRaises(ErrorVoz):
            confirmar_transcripcion(original, " ")

    def test_fallida_no_se_puede_confirmar(self):
        registro = Transcriptor(motor=MotorFalso(error=ErrorVoz("modelo_no_disponible", "Sin pesos."))).transcribir(self.audio)
        self.assertEqual(registro["error"]["codigo"], "modelo_no_disponible")
        with self.assertRaises(ErrorVoz) as contexto:
            confirmar_transcripcion(registro)
        self.assertEqual(contexto.exception.codigo, "confirmacion_no_permitida")

    def test_error_del_proveedor_y_resultado_malformado(self):
        for motor in (MotorFalso(error=RuntimeError("falló el motor")), MotorFalso(resultado={"segmentos": []})):
            registro = Transcriptor(motor=motor).transcribir(self.audio)
            self.assertEqual(registro["estado_procesamiento"], "fallida")
            self.assertEqual(registro["error"]["codigo"], "error_proveedor")

    def test_exportacion_valida_sin_sobrescribir(self):
        registro = confirmar_transcripcion(self.transcripcion())
        destino = self.raiz / "salida" / "transcripciones.json"
        exportar_transcripciones(destino, [registro])
        self.assertEqual(validar_transcripciones(leer_json(destino)), [registro])
        with self.assertRaises(FileExistsError):
            exportar_transcripciones(destino, [registro])
        self.assertEqual(json.loads(destino.read_text(encoding="utf-8"))["version_esquema"], "1.0.0")

    def test_adaptador_faster_whisper_consume_generador_y_no_descarga(self):
        llamadas = {}

        class ModeloFalso:
            def __init__(self, modelo, **kwargs):
                llamadas["carga"] = (modelo, kwargs)

            def transcribe(self, audio, **kwargs):
                llamadas["transcribe"] = (audio, kwargs)
                def segmentos():
                    llamadas["consumido"] = True
                    yield types.SimpleNamespace(start=0.1, end=0.4, text=" Hola, esta es una prueba.")
                return segmentos(), types.SimpleNamespace(duration=0.5, language="es")

        modulo = types.ModuleType("faster_whisper")
        modulo.WhisperModel = ModeloFalso
        with patch.dict("sys.modules", {"faster_whisper": modulo}):
            registro = Transcriptor(motor=FasterWhisperMotor()).transcribir(self.audio)
        self.assertEqual(registro["estado_procesamiento"], "generada")
        self.assertTrue(llamadas["consumido"])
        self.assertEqual(llamadas["carga"], ("base", {"device": "cpu", "compute_type": "int8", "local_files_only": True}))
        self.assertEqual(llamadas["transcribe"][1], {"language": "es", "beam_size": 5})

    def test_adaptador_informa_dependencia_y_modelo_ausentes(self):
        with patch.dict("sys.modules", {"faster_whisper": None}):
            sin_paquete = Transcriptor(motor=FasterWhisperMotor()).transcribir(self.audio)
        self.assertEqual(sin_paquete["error"]["codigo"], "dependencia_no_instalada")

        class ModeloAusente:
            def __init__(self, *args, **kwargs):
                raise FileNotFoundError("pesos no presentes en caché")

        modulo = types.ModuleType("faster_whisper")
        modulo.WhisperModel = ModeloAusente
        with patch.dict("sys.modules", {"faster_whisper": modulo}):
            sin_pesos = Transcriptor(motor=FasterWhisperMotor()).transcribir(self.audio)
        self.assertEqual(sin_pesos["error"]["codigo"], "modelo_no_disponible")
        self.assertIsNone(sin_pesos["texto_final"])

        class ComputoNoSoportado:
            def __init__(self, *args, **kwargs):
                raise ValueError("Requested int8 compute type is not supported")

        modulo.WhisperModel = ComputoNoSoportado
        with patch.dict("sys.modules", {"faster_whisper": modulo}):
            sin_int8 = Transcriptor(motor=FasterWhisperMotor()).transcribir(self.audio)
        self.assertEqual(sin_int8["error"]["codigo"], "configuracion_no_soportada")


if __name__ == "__main__":
    unittest.main()
