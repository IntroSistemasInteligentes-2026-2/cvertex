from app.service.recomendacion.diagnostico import sumar


def test_sumar() -> None:
    assert sumar(2, 3) == 5
