class CVError(Exception):
    status_code = 422
    codigo: str | None = None


class PDFInvalido(CVError):
    pass


class PDFDemasiadoGrande(CVError):
    status_code = 413


class ProcesamientoCVInvalido(PDFInvalido):
    codigo = "jobicy_procesamiento_fallido"


class ModeloNoDisponible(CVError):
    status_code = 503

    def __init__(self, mensaje: str, *, codigo: str) -> None:
        super().__init__(mensaje)
        self.codigo = codigo
