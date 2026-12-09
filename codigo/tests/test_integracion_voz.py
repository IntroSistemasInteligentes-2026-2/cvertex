"""Integración de transcripciones confirmadas sin STT ni Ollama."""

import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from app.domain.contratos_lote import ErrorValidacion, leer_json, validar_perfiles, validar_vacantes
from app.domain.contratos_entrevista import validar_respuestas_entrevista
from app.domain.contratos_voz import validar_transcripciones
from app.useCase.gestionar_entrevista import evaluar_respuestas, preparar_entrevista
from app.service.entrevistas.entrevista_texto import (
    GeneradorReglas, cargar_entradas_entrevista, exportar_resultados_entrevista, lote, )
from app.useCase.integrar_respuesta_voz import respuesta_desde_transcripcion, validar_vinculos_voz
from app.service.voz.transcripcion import confirmar_transcripcion

RAIZ = Path(__file__).resolve().parents[1] / "back-end"


class EvaluadorSimulado:
    def __init__(self):
        self.recibidas = []

    def evaluar(self, pregunta, respuesta, version_rubrica):
        self.recibidas.append((pregunta, respuesta, version_rubrica))
        return {
            "respuesta_id": respuesta["respuesta_id"],
            "pregunta_id": pregunta["pregunta_id"],
            "version_rubrica": version_rubrica,
            "puntajes": {c: 1 for c in ("pertinencia", "cobertura", "razonamiento", "claridad")},
            "fortalezas": ["Describe una acción concreta."],
            "omisiones": [],
            "sugerencia_mejora": "Explica con más detalle el resultado.",
        }


class IntegracionVozTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = RAIZ / "datos" / "sinteticos"
        cls.perfiles = validar_perfiles(leer_json(base / "recomendadores" / "perfiles.json"))
        cls.vacantes = validar_vacantes(leer_json(base / "recomendadores" / "vacantes.json"))
        cls.solicitudes, cls.respuestas_texto = cargar_entradas_entrevista(base / "entrevistas")
        cls.transcripciones_base = validar_transcripciones(leer_json(base / "entrevistas" / "transcripciones_voz.json"))

    def setUp(self):
        self.solicitud = {**self.solicitudes[0], "modalidad_respuesta": "voz"}
        self.entrevista = preparar_entrevista(self.solicitud, self.perfiles, self.vacantes, GeneradorReglas())
        self.pendiente = deepcopy(self.transcripciones_base[0])
        self.confirmada = confirmar_transcripcion(self.pendiente)
        self.transcripciones = [self.confirmada]

    def respuesta(self, transcripcion=None, pregunta_id=None, respuesta_id="respuesta_voz_001"):
        registro = transcripcion or self.confirmada
        return respuesta_desde_transcripcion(
            registro, self.transcripciones, self.entrevista,
            pregunta_id or self.entrevista["preguntas"][0]["pregunta_id"], respuesta_id,
        )

    def assert_codigo(self, codigo, funcion, *args):
        with self.assertRaises(ErrorValidacion) as contexto:
            funcion(*args)
        self.assertEqual(contexto.exception.codigo, codigo)

    def test_confirmada_se_convierte_y_evaluacion_reglas_conserva_traza(self):
        respuesta = self.respuesta()
        self.assertEqual(respuesta["texto_respuesta"], self.confirmada["texto_final"])
        self.assertEqual((respuesta["origen_respuesta"], respuesta["transcripcion_id"]),
                         ("voz", self.confirmada["transcripcion_id"]))
        validar_respuestas_entrevista(lote([respuesta]))
        entrevista, evaluaciones, resumen = evaluar_respuestas(self.entrevista, [respuesta], transcripciones=self.transcripciones)
        self.assertEqual(entrevista["estado"], "en_curso")  # Quedan dos preguntas sin responder.
        self.assertEqual(resumen["respuestas_evaluadas"], 1)
        self.assertEqual(evaluaciones[0]["respuesta_id"], respuesta["respuesta_id"])
        with tempfile.TemporaryDirectory() as temporal:
            rutas = exportar_resultados_entrevista(
                temporal, [entrevista], evaluaciones, [resumen], [self.solicitud], [respuesta], self.transcripciones,
            )
            self.assertEqual(leer_json(rutas["evaluaciones_respuesta.json"])["registros"], evaluaciones)

    def test_corregida_usa_solo_texto_final_y_evaluador_externo_recibe_texto(self):
        correccion = self.pendiente["texto_transcrito"] + " Verifiqué también los totales del reporte."
        corregida = confirmar_transcripcion(self.pendiente, correccion)
        self.transcripciones = [corregida]
        respuesta = self.respuesta(corregida)
        self.assertEqual(respuesta["texto_respuesta"], correccion)
        self.assertNotEqual(respuesta["texto_respuesta"], corregida["texto_transcrito"])
        evaluador = EvaluadorSimulado()
        _, evaluaciones, resumen = evaluar_respuestas(self.entrevista, [respuesta], evaluador, self.transcripciones)
        self.assertEqual(resumen["respuestas_evaluadas"], 1)
        self.assertEqual(evaluaciones[0]["puntajes"]["pertinencia"], 1)
        self.assertEqual(evaluador.recibidas[0][1], respuesta)

    def test_texto_y_voz_coexisten_en_una_entrevista(self):
        voz = self.respuesta()
        texto = deepcopy(self.respuestas_texto[1])
        _, evaluaciones, resumen = evaluar_respuestas(self.entrevista, [voz, texto], transcripciones=self.transcripciones)
        self.assertEqual(resumen["respuestas_evaluadas"], 2)
        self.assertEqual({e["respuesta_id"] for e in evaluaciones}, {voz["respuesta_id"], texto["respuesta_id"]})

    def test_pendiente_y_fallida_se_rechazan(self):
        self.transcripciones = [self.pendiente]
        self.assert_codigo("transcripcion_no_confirmada", self.respuesta, self.pendiente)
        fallida = deepcopy(self.pendiente)
        fallida.update({"texto_transcrito": None, "texto_final": None, "segmentos": [],
                        "estado_procesamiento": "fallida", "estado_confirmacion": "no_aplica",
                        "error": {"codigo": "sin_voz", "detalle": "Sin voz reconocible."}})
        self.transcripciones = [fallida]
        self.assert_codigo("transcripcion_no_confirmada", self.respuesta, fallida)

    def test_texto_final_vacio_o_contrato_invalido(self):
        invalida = {**self.confirmada, "texto_final": ""}
        self.transcripciones = [invalida]
        self.assert_codigo("texto_vacio", self.respuesta, invalida)
        invalida = {**self.confirmada, "estado_confirmacion": "corregida"}
        self.transcripciones = [invalida]
        self.assert_codigo("confirmacion_invalida", self.respuesta, invalida)

    def test_id_inexistente_y_registro_contradictorio(self):
        ajena = {**self.confirmada, "transcripcion_id": "transcripcion_inexistente"}
        self.assert_codigo("referencia_inexistente", self.respuesta, ajena)
        contradiccion = {**self.confirmada, "audio_ref": "otro_audio.wav"}
        self.assert_codigo("referencia_incompatible", self.respuesta, contradiccion)
        respuesta = {**self.respuesta(), "transcripcion_id": "transcripcion_inexistente"}
        self.assert_codigo("referencia_inexistente", validar_vinculos_voz, [respuesta], self.transcripciones, [self.entrevista])

    def test_pregunta_y_entrevista_inexistentes(self):
        self.assert_codigo("referencia_inexistente", self.respuesta, self.confirmada, "pregunta_ajena")
        respuesta = {**self.respuesta(), "entrevista_id": "entrevista_ajena"}
        self.assert_codigo("referencia_inexistente", validar_vinculos_voz, [respuesta], self.transcripciones, [self.entrevista])

    def test_texto_distinto_o_transcripcion_reutilizada(self):
        respuesta = {**self.respuesta(), "texto_respuesta": self.confirmada["texto_transcrito"] + " añadido"}
        self.assert_codigo("texto_no_confirmado", validar_vinculos_voz, [respuesta], self.transcripciones, [self.entrevista])
        primera = self.respuesta()
        segunda = {**primera, "respuesta_id": "respuesta_voz_002", "pregunta_id": self.entrevista["preguntas"][1]["pregunta_id"]}
        self.assert_codigo("transcripcion_reutilizada", validar_vinculos_voz, [primera, segunda], self.transcripciones, [self.entrevista])

    def test_duplicados_y_version_incompatible(self):
        self.assert_codigo("duplicado", validar_vinculos_voz, [self.respuesta()], self.transcripciones * 2, [self.entrevista])
        documento = {"version_esquema": "2.0.0", "registros": self.transcripciones}
        self.assert_codigo("version_esquema_no_admitida", validar_transcripciones, documento)

    def test_evaluacion_y_exportacion_exigen_prueba_de_confirmacion(self):
        respuesta = self.respuesta()
        self.assert_codigo("transcripcion_requerida", evaluar_respuestas, self.entrevista, [respuesta])
        entrevista, evaluaciones, resumen = evaluar_respuestas(self.entrevista, [respuesta], transcripciones=self.transcripciones)
        with tempfile.TemporaryDirectory() as temporal:
            self.assert_codigo("transcripcion_requerida", exportar_resultados_entrevista,
                               temporal, [entrevista], evaluaciones, [resumen], [self.solicitud], [respuesta])
            self.assertFalse(list(Path(temporal).glob("*.json")))

    def test_regresion_respuestas_textuales_sin_transcripciones(self):
        entrevista = preparar_entrevista(self.solicitudes[0], self.perfiles, self.vacantes)
        final, evaluaciones, resumen = evaluar_respuestas(entrevista, deepcopy(self.respuestas_texto))
        self.assertEqual(final["estado"], "finalizada")
        self.assertEqual((len(evaluaciones), resumen["respuestas_evaluadas"]), (3, 3))


if __name__ == "__main__":
    unittest.main()
