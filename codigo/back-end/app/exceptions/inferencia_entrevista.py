class ErrorInferencia(RuntimeError):
    def __init__(self, codigo: str, detalle: str):
        self.codigo = codigo
        super().__init__(detalle)
