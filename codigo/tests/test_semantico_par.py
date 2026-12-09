from dataclasses import replace

import numpy as np
import pytest

from app.domain.contratos_lote import ErrorValidacion
from app.service.recomendacion.semantico_lote import CONFIGURACION_E5, comparar_par


class CodificadorParPrueba:
    configuracion = replace(CONFIGURACION_E5, dimension=2)

    def __init__(self, vectores):
        self.vectores = vectores
        self.medidos = None
        self.codificados = None

    def longitudes_tokens(self, textos):
        self.medidos = textos
        return [512, 513]

    def codificar(self, textos):
        self.codificados = textos
        return np.asarray(self.vectores, dtype=np.float32)


def test_par_reutiliza_textos_y_coseno_sin_umbral():
    codificador = CodificadorParPrueba([[3, 0], [-2, 2]])
    resultado = comparar_par(
        codificador, {"texto_perfil": "Café\nPython"},
        {"cargo": "Ana\u0301lisis", "texto_vacante": "Datos\toperativos"},
    )

    assert codificador.codificados == codificador.medidos == (
        "query: Café Python", "passage: Análisis Datos operativos",
    )
    assert resultado.configuracion == codificador.configuracion
    assert resultado.puntaje == pytest.approx(-(2 ** -0.5))
    assert (resultado.tokens_perfil, resultado.tokens_oferta) == (512, 513)


@pytest.mark.parametrize(("vectores", "codigo"), [
    ([[1, 0]], "forma_embedding_invalida"),
    ([[1, 0], [0, 0]], "norma_embedding_invalida"),
    ([[1, 0], [0, float("nan")]], "embedding_invalido"),
])
def test_par_rechaza_vectores_invalidos(vectores, codigo):
    with pytest.raises(ErrorValidacion) as error:
        comparar_par(CodificadorParPrueba(vectores), {"texto_perfil": "Python"}, {
            "cargo": "Analista", "texto_vacante": "Datos operativos",
        })
    assert error.value.codigo == codigo
