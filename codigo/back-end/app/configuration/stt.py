from dataclasses import dataclass

from app.exceptions.transcripcion import ErrorVoz


@dataclass(frozen=True)
class ConfiguracionSTT:
    modelo: str = "base"  # Multilingüe; base.en no sirve para español.
    idioma: str = "es"  # "auto" pide detección al proveedor.
    dispositivo: str = "cpu"
    tipo_computo: str = "int8"
    permitir_descarga: bool = False
    beam_size: int = 5

    def __post_init__(self) -> None:
        if not isinstance(self.modelo, str) or not self.modelo.strip() or self.modelo.casefold().endswith(".en"):
            raise ErrorVoz("modelo_no_soportado", "Usa un modelo Whisper multilingüe o una ruta local válida.")
        if self.idioma not in ("es", "auto"):
            raise ErrorVoz("idioma_no_soportado", "Esta fase admite idioma 'es' o detección 'auto'.")
        if self.dispositivo != "cpu" or self.tipo_computo not in ("int8", "float32"):
            raise ErrorVoz("configuracion_no_soportada", "Esta fase usa CPU con int8 o float32.")
        if type(self.permitir_descarga) is not bool or type(self.beam_size) is not int or not 1 <= self.beam_size <= 10:
            raise ErrorVoz("configuracion_no_soportada", "Descarga debe ser booleana y beam_size estar entre 1 y 10.")
