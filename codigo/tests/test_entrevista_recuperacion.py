"""Casos deterministas del contrato y la recuperación de preguntas."""

import json

import pytest

from app.domain.contratos_lote import leer_json, validar_perfiles, validar_vacantes
from app.domain.contratos_entrevista import validar_entrevistas
from app.service.entrevistas.entrevista_llm import GeneradorLLM
from app.service.entrevistas.entrevista_texto import GeneradorReglas, lote
from app.useCase.gestionar_entrevista import preparar_entrevista
from app.exceptions.llm import ErrorLlamaCpp


@pytest.fixture
def contexto():
    from pathlib import Path
    base = Path(__file__).resolve().parents[1] / "back-end" / "datos" / "sinteticos" / "recomendadores"
    perfil = validar_perfiles(leer_json(base / "perfiles.json"))[0]
    vacante = validar_vacantes(leer_json(base / "vacantes.json"))[0]
    solicitud = {"entrevista_id": "entrevista_prueba_4", "perfil_id": perfil["perfil_id"],
                 "version_perfil": perfil["version_perfil"], "vacante_id": vacante["vacante_id"],
                 "version_vacante": vacante["version_vacante"], "cantidad_preguntas": 4,
                 "modalidad_respuesta": "voz"}
    return solicitud, perfil, vacante


class Secuencia:
    def __init__(self, *salidas):
        self.salidas = list(salidas)
        self.mensajes = []

    def generar(self, mensajes, esquema):
        self.mensajes.append(mensajes)
        salida = self.salidas.pop(0)
        if isinstance(salida, Exception):
            raise salida
        return salida


def valido(contexto):
    solicitud, perfil, vacante = contexto
    return json.dumps({"preguntas": GeneradorReglas().generar(solicitud, perfil, vacante)}, ensure_ascii=False)


@pytest.mark.parametrize("primera", ["{", '{"preguntas":[]}', ErrorLlamaCpp("salida_truncada_llama_cpp", "límite")])
def test_corrige_salida_recuperable(contexto, primera):
    cliente = Secuencia(primera, valido(contexto))
    solicitud, perfil, vacante = contexto
    entrevista = preparar_entrevista(solicitud, [perfil], [vacante], GeneradorLLM(cliente))
    validar_entrevistas(lote([entrevista]))
    assert len(entrevista["preguntas"]) == 4
    assert len(cliente.mensajes) == 2
    assert cliente.mensajes[0] != cliente.mensajes[1]


def test_json_correcto_una_sola_llamada(contexto):
    cliente = Secuencia(valido(contexto))
    solicitud, perfil, vacante = contexto
    assert len(preparar_entrevista(solicitud, [perfil], [vacante], GeneradorLLM(cliente))["preguntas"]) == 4
    assert len(cliente.mensajes) == 1


def test_modelo_ausente_no_reintenta(contexto):
    cliente = Secuencia(ErrorLlamaCpp("modelo_no_disponible", "ausente"))
    solicitud, perfil, vacante = contexto
    with pytest.raises(ErrorLlamaCpp, match="ausente"):
        preparar_entrevista(solicitud, [perfil], [vacante], GeneradorLLM(cliente))
    assert len(cliente.mensajes) == 1
