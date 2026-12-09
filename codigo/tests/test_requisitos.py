import pytest

from app.service.recomendacion.requisitos import comprobar_requisitos


def test_habilidades_declaradas_y_ausentes():
    perfil = {
        "habilidades": [" JAVA ", "normalizacio\u0301n"],
        "experiencia_meses": None,
        "texto_perfil": "Interés en JavaScript.",
        "modalidades_preferidas": ["remoto"],
    }
    vacante = {
        "habilidades_requeridas": ["java", "javascript", "normalización", "git"],
        "experiencia_minima_meses": None,
        "modalidad": "presencial",
    }
    comprobaciones = comprobar_requisitos(perfil, vacante)
    assert [(c["valor_requerido"], c["estado"], c["valor_perfil"]) for c in comprobaciones] == [
        ("java", "cumple", "java"),
        ("javascript", "sin_evidencia", None),
        ("normalización", "cumple", "normalización"),
        ("git", "sin_evidencia", None),
    ]
    assert {c["requisito"] for c in comprobaciones} == {"habilidad"}


@pytest.mark.parametrize(
    ("experiencia", "minimo", "estado"),
    [(24, 12, "cumple"), (12, 12, "cumple"), (0, 12, "no_cumple"), (None, 12, "sin_evidencia"),
     (None, 0, "cumple"), (0, 0, "cumple")],
)
def test_experiencia(experiencia, minimo, estado):
    perfil = {"habilidades": [], "experiencia_meses": experiencia}
    vacante = {"habilidades_requeridas": [], "experiencia_minima_meses": minimo}
    assert comprobar_requisitos(perfil, vacante) == [{
        "requisito": "experiencia_minima_meses",
        "estado": estado,
        "valor_perfil": experiencia,
        "valor_requerido": minimo,
    }]


@pytest.mark.parametrize("experiencia", [None, 36])
def test_minimo_desconocido_omite_la_comprobacion(experiencia):
    perfil = {"habilidades": [], "experiencia_meses": experiencia}
    vacante = {"habilidades_requeridas": [], "experiencia_minima_meses": None}
    assert comprobar_requisitos(perfil, vacante) == []
