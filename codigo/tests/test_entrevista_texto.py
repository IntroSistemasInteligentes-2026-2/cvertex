"""Pruebas deterministas del contrato y flujo de entrevistas escritas."""

import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from app.domain.contratos_lote import ErrorValidacion, leer_json, validar_perfiles, validar_vacantes
from app.domain.contratos_entrevista import (
    validar_entrevistas,
    validar_evaluaciones_respuesta,
    validar_respuestas_entrevista,
    validar_resumenes_entrevista,
    validar_solicitudes_entrevista,
)
from app.useCase.gestionar_entrevista import evaluar_respuestas, preparar_entrevista
from app.service.entrevistas.entrevista_texto import (
    cargar_entradas_entrevista,
    exportar_resultados_entrevista,
    lote,
    validar_referencias_respuestas,
    validar_referencias_solicitudes_entrevista,
)

RAIZ = Path(__file__).resolve().parents[1] / "back-end"


class EntrevistaTextoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = RAIZ / "datos" / "sinteticos"
        cls.perfiles = validar_perfiles(leer_json(base / "recomendadores" / "perfiles.json"))
        cls.vacantes = validar_vacantes(leer_json(base / "recomendadores" / "vacantes.json"))
        cls.solicitudes, cls.respuestas = cargar_entradas_entrevista(base / "entrevistas")

    def setUp(self):
        self.solicitud = deepcopy(self.solicitudes[0])
        self.entrevista = preparar_entrevista(self.solicitud, self.perfiles, self.vacantes)
        self.respuestas_locales = deepcopy(self.respuestas)

    def comprobar_error(self, codigo, funcion, *args):
        with self.assertRaises(ErrorValidacion) as contexto:
            funcion(*args)
        self.assertEqual(contexto.exception.codigo, codigo)

    def test_flujo_completo_y_resumen(self):
        entrevista, evaluaciones, resumen = evaluar_respuestas(self.entrevista, self.respuestas_locales)
        self.assertEqual(entrevista["estado"], "finalizada")
        self.assertEqual(len(evaluaciones), 3)
        self.assertEqual(resumen["respuestas_evaluadas"], 3)
        self.assertTrue(all(type(e["puntajes"][c]) is int and 0 <= e["puntajes"][c] <= 2 for e in evaluaciones for c in e["puntajes"]))
        self.assertEqual(set(resumen["promedio_por_criterio"]), {"pertinencia", "cobertura", "razonamiento", "claridad"})
        self.assertEqual([p["requisito_evaluado"] for p in entrevista["preguntas"]], ["python", "sql", "experiencia_minima_meses"])

    def test_solicitud_exige_version_y_cantidad(self):
        mala = {**self.solicitud, "cantidad_preguntas": 2}
        self.comprobar_error("fuera_de_rango", validar_solicitudes_entrevista, lote([mala]))
        mala = {**self.solicitud, "version_perfil": True}
        self.comprobar_error("tipo_invalido", validar_solicitudes_entrevista, lote([mala]))
        mala = {**self.solicitud, "modalidad_respuesta": "video"}
        self.comprobar_error("categoria_invalida", validar_solicitudes_entrevista, lote([mala]))

    def test_referencias_versionadas(self):
        mala = {**self.solicitud, "version_vacante": 2}
        self.comprobar_error("referencia_inexistente", validar_referencias_solicitudes_entrevista, [mala], self.perfiles, self.vacantes)
        mala = {**self.solicitud, "version_perfil": 2}
        self.comprobar_error("referencia_inexistente", validar_referencias_solicitudes_entrevista, [mala], self.perfiles, self.vacantes)

    def test_tres_a_cinco_preguntas_y_requisitos(self):
        for cantidad in (3, 4, 5):
            entrevista = preparar_entrevista({**self.solicitud, "cantidad_preguntas": cantidad}, self.perfiles, self.vacantes)
            self.assertEqual(len(entrevista["preguntas"]), cantidad)
            self.assertEqual([p["orden"] for p in entrevista["preguntas"]], list(range(1, cantidad + 1)))
            self.assertTrue(all(set(p["rubrica"]) == {"pertinencia", "cobertura", "razonamiento", "claridad"} for p in entrevista["preguntas"]))

    def test_vacante_sin_requisitos_explicitos(self):
        vacantes = deepcopy(self.vacantes)
        vacantes[0]["habilidades_requeridas"] = []
        vacantes[0]["experiencia_minima_meses"] = None
        self.comprobar_error("requisitos_insuficientes", preparar_entrevista, self.solicitud, self.perfiles, vacantes)

    def test_generador_externo_no_puede_inventar_requisitos(self):
        class GeneradorAjeno:
            def generar(self, solicitud, perfil, vacante):
                preguntas = deepcopy(self.entrevista["preguntas"])
                preguntas[0]["requisito_evaluado"] = "habilidad_inventada"
                return preguntas

        generador = GeneradorAjeno()
        generador.entrevista = self.entrevista
        self.comprobar_error("requisito_inexistente", preparar_entrevista, self.solicitud, self.perfiles, self.vacantes, generador)

    def test_rubrica_y_orden_invalidos(self):
        entrevista = deepcopy(self.entrevista)
        entrevista["preguntas"][0]["rubrica"]["claridad"] = ""
        self.comprobar_error("texto_vacio", validar_entrevistas, lote([entrevista]))
        entrevista = deepcopy(self.entrevista)
        entrevista["preguntas"][1]["orden"] = 1
        self.comprobar_error("orden_invalido", validar_entrevistas, lote([entrevista]))

    def test_relaciones_y_duplicados_de_respuesta(self):
        mala = {**self.respuestas_locales[0], "pregunta_id": "pregunta_ajena"}
        self.comprobar_error("referencia_inexistente", validar_referencias_respuestas, [mala], [self.entrevista])
        duplicada = {**self.respuestas_locales[0], "respuesta_id": "otra_respuesta"}
        self.comprobar_error("duplicado", validar_referencias_respuestas, [self.respuestas_locales[0], duplicada], [self.entrevista])

    def test_voz_sin_transcripcion_validada_no_se_evaluara(self):
        mala = {**self.respuestas_locales[0], "origen_respuesta": "voz"}
        self.comprobar_error("valor_invalido", validar_respuestas_entrevista, lote([mala]))
        voz = {**mala, "transcripcion_id": "transcripcion_001"}
        validar_respuestas_entrevista(lote([voz]))
        self.comprobar_error("transcripcion_requerida", evaluar_respuestas, self.entrevista, [voz])

    def test_pendiente_y_promedios_null(self):
        respuestas = [{**self.respuestas_locales[0], "texto_respuesta": "Aplicaría algo diferente aquí."}]
        entrevista, evaluaciones, resumen = evaluar_respuestas(self.entrevista, respuestas)
        self.assertEqual(entrevista["estado"], "en_curso")
        self.assertEqual(evaluaciones, [])
        self.assertEqual(resumen["respuestas_evaluadas"], 0)
        self.assertTrue(all(valor is None for valor in resumen["promedio_por_criterio"].values()))
        self.assertTrue(any("pendiente" in texto.lower() for texto in resumen["acciones_mejora"]))

    def test_rangos_de_puntajes_y_resumen(self):
        _, evaluaciones, resumen = evaluar_respuestas(self.entrevista, self.respuestas_locales)
        evaluaciones[0]["puntajes"]["claridad"] = 3
        self.comprobar_error("fuera_de_rango", validar_evaluaciones_respuesta, lote(evaluaciones))
        resumen["respuestas_evaluadas"] = 0
        self.comprobar_error("valor_invalido", validar_resumenes_entrevista, lote([resumen]))

    def test_exportacion_rechaza_promedio_incorrecto(self):
        entrevista, evaluaciones, resumen = evaluar_respuestas(self.entrevista, self.respuestas_locales)
        resumen["promedio_por_criterio"]["claridad"] = 0
        with tempfile.TemporaryDirectory() as temporal:
            self.comprobar_error("promedio_incompatible", exportar_resultados_entrevista, temporal, [entrevista], evaluaciones, [resumen], [self.solicitud], self.respuestas_locales)
            self.assertFalse(list(Path(temporal).glob("*.json")))

    def test_exportacion_importacion_y_referencias(self):
        entrevista, evaluaciones, resumen = evaluar_respuestas(self.entrevista, self.respuestas_locales)
        with tempfile.TemporaryDirectory() as temporal:
            rutas = exportar_resultados_entrevista(temporal, [entrevista], evaluaciones, [resumen], [self.solicitud], self.respuestas_locales)
            self.assertEqual(validar_entrevistas(leer_json(rutas["entrevistas.json"])), [entrevista])
            self.assertEqual(validar_evaluaciones_respuesta(leer_json(rutas["evaluaciones_respuesta.json"])), evaluaciones)
            self.assertEqual(validar_resumenes_entrevista(leer_json(rutas["resumenes_entrevista.json"])), [resumen])
            self.assertTrue(all(json.loads(p.read_text(encoding="utf-8"))["version_esquema"] == "1.0.0" for p in rutas.values()))
            mala = {**evaluaciones[0], "pregunta_id": "otra"}
            self.comprobar_error("referencia_inexistente", exportar_resultados_entrevista, temporal, [entrevista], [mala], [resumen], [self.solicitud], self.respuestas_locales)


if __name__ == "__main__":
    unittest.main()
