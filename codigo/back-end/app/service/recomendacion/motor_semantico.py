"""Acceso compartido a E5 para el ranking y la comparación de un par."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from threading import Lock

from app.domain.contratos_lote import Registro
from app.domain.configuracion_semantica import Codificador, ConfiguracionSemantica
from app.domain.similitud_semantica_dto import CodificadorConLongitudes, SimilitudPar
from app.service.recomendacion.semantico_lote import CodificadorE5, RecomendadorSemantico, comparar_par

from app.configuration.settings import settings
from app.exceptions.recomendacion import ModeloE5NoDisponible


def _cargar_codificador() -> Codificador:
    ruta = settings.resolve_path(settings.cache_modelos_e5)
    if not ruta.is_dir():
        raise OSError("No existe la caché local de modelos.")
    return CodificadorE5(ruta)


class MotorSemantico:
    """Comparte el codificador y el índice del catálogo activo en un proceso."""

    def __init__(self, cargar: Callable[[], Codificador] = _cargar_codificador) -> None:
        self._cargar = cargar
        self._codificador: Codificador | None = None
        self._indice: RecomendadorSemantico | None = None
        self._clave: tuple[str, ConfiguracionSemantica] | None = None
        self._cerrojo = Lock()

    @contextmanager
    def _usar_codificador(self) -> Iterator[Codificador]:
        # Serializa la carga inicial, la inferencia y el acceso al índice.
        with self._cerrojo:
            try:
                if self._codificador is None:
                    self._codificador = self._cargar()
                yield self._codificador
            except (ImportError, OSError, RuntimeError, ValueError) as error:
                raise ModeloE5NoDisponible(
                    "E5 no está disponible. Revisa las dependencias semánticas y la caché local del modelo."
                ) from error

    def recomendar(
        self, catalogo: list[Registro], huella: str, perfil: Registro, solicitud: Registro,
    ) -> Registro:
        with self._usar_codificador() as codificador:
            clave = (huella, codificador.configuracion)
            if self._indice is None or self._clave != clave:
                self._indice = RecomendadorSemantico(catalogo, codificador)
                self._clave = clave
            (ranking,) = self._indice.generar_rankings([perfil], [solicitud])
            return ranking

    def comparar(self, perfil: Registro, oferta: Registro) -> SimilitudPar:
        with self._usar_codificador() as codificador:
            if not isinstance(codificador, CodificadorConLongitudes):
                raise RuntimeError("El codificador no puede medir el truncamiento del par.")
            return comparar_par(codificador, perfil, oferta)
