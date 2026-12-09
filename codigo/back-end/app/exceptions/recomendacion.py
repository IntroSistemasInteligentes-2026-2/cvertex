from app.exceptions.errors import CVError


class ErrorValidacion(ValueError):
    """Violación del contrato de datos de Brayan."""

    def __init__(self, codigo: str, ruta: str, detalle: str) -> None:
        self.codigo = codigo
        self.ruta = ruta
        self.detalle = detalle
        super().__init__(f"{ruta}: {detalle}")


class PerfilNoRecomendable(CVError):
    pass


class PerfilNoEncontrado(CVError):
    status_code = 404


class VersionPerfilDesactualizada(CVError):
    status_code = 409


class CatalogoNoDisponible(CVError):
    status_code = 503


class ModeloE5NoDisponible(CVError):
    status_code = 503
