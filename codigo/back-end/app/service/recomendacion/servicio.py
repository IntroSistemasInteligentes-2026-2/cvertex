from pathlib import Path
from threading import Lock
from uuid import NAMESPACE_URL, uuid4, uuid5

from app.domain.contratos_lote import leer_json, validar_vacantes
from app.service.recomendacion.referencias_lote import validar_referencias_rankings
from app.service.recomendacion.semantico_lote import huella_catalogo
from app.service.recomendacion.tfidf_lote import RecomendadorTfidf

from app.configuration.settings import settings
from app.domain.enums_recomendacion import MetodoRecomendacion, Modalidad, TipoDato
from app.domain.perfil_dto import PerfilDTO
from app.domain.recomendacion_dto import (
    LoteDTO,
    PerfilRecomendadorDTO,
    RankingDTO,
    RecomendacionesDTO,
    SolicitudRecomendacionDTO,
    VacanteDTO,
    VacanteRecomendadaDTO,
    VacanteRefDTO,
)
from app.exceptions.recomendacion import CatalogoNoDisponible, PerfilNoRecomendable, VersionPerfilDesactualizada

from .motor_semantico import MotorSemantico
from .perfiles import AlmacenPerfiles, declaracion_confirmada

_ALIASES_MODALIDAD = {
    "remote": Modalidad.REMOTO,
    "on-site": Modalidad.PRESENCIAL,
    "onsite": Modalidad.PRESENCIAL,
    "hybrid": Modalidad.HIBRIDO,
    "híbrido": Modalidad.HIBRIDO,
    "híbrida": Modalidad.HIBRIDO,
    "hibrida": Modalidad.HIBRIDO,
    "no especificado": Modalidad.NO_ESPECIFICADO,
}
_cerrojo_catalogo = Lock()
_perfiles = AlmacenPerfiles()
_motor_semantico = MotorSemantico()


def _modalidades(valores: list[str]) -> list[Modalidad]:
    modalidades = []
    for valor in valores:
        clave = valor.strip().casefold()
        if not clave:
            continue
        try:
            modalidad = _ALIASES_MODALIDAD.get(clave) or Modalidad(clave)
        except ValueError as error:
            raise PerfilNoRecomendable(
                "Usa remoto, presencial, hibrido o no_especificado en modalidades_preferidas."
            ) from error
        if modalidad not in modalidades:
            modalidades.append(modalidad)
    return modalidades


def adaptar_perfil(perfil: PerfilDTO) -> PerfilRecomendadorDTO:
    perfil_id = (perfil.perfil_id or "").strip()
    if not perfil_id:
        raise PerfilNoRecomendable("El perfil requiere perfil_id.")

    habilidades = list(dict.fromkeys(h.strip() for h in perfil.habilidades if h.strip()))
    bloques = [perfil.cargo_objetivo, perfil.experiencia_texto, perfil.educacion_texto,
               ", ".join(habilidades)]
    texto = "\n".join(bloque.strip() for bloque in bloques if bloque and bloque.strip())
    if not texto:
        raise PerfilNoRecomendable("Agrega un cargo, experiencia, educación o habilidades al perfil.")
    try:
        tipo = TipoDato(perfil.tipo_dato) if perfil.tipo_dato is not None else TipoDato.REAL
    except ValueError as error:
        raise PerfilNoRecomendable("tipo_dato debe ser real o ficticio.") from error

    return PerfilRecomendadorDTO(
        perfil_id=perfil_id,
        version_perfil=perfil.version_perfil or 1,
        documento_id=f"documento_{uuid5(NAMESPACE_URL, 'cvertex:' + perfil_id).hex}",
        texto_perfil=texto,
        habilidades=habilidades,
        experiencia_meses=perfil.experiencia_meses,
        ubicaciones_preferidas=[ubic.strip() for ubic in perfil.ubicaciones_preferidas if ubic.strip()],
        modalidades_preferidas=_modalidades(perfil.modalidades_preferidas),
        tipo_dato=tipo,
    )


def obtener_almacen_perfiles() -> AlmacenPerfiles:
    return _perfiles


def obtener_motor_semantico() -> MotorSemantico:
    return _motor_semantico


class ServicioRecomendacion:
    def __init__(
        self, catalogo: list[VacanteDTO], perfiles: AlmacenPerfiles | None = None,
        motor_semantico: MotorSemantico | None = None,
    ) -> None:
        self._perfiles = perfiles if perfiles is not None else AlmacenPerfiles()
        self._motor_semantico = motor_semantico if motor_semantico is not None else MotorSemantico()
        self._vacantes = {(v.vacante_id, v.version_vacante): v for v in catalogo}
        self._candidatas = [
            VacanteRefDTO(vacante_id=v.vacante_id, version_vacante=v.version_vacante)
            for v in catalogo
        ]
        self._catalogo = [v.model_dump(mode="json") for v in catalogo]
        self._huella = huella_catalogo(self._catalogo)
        self._tfidf = RecomendadorTfidf(self._catalogo)

    def obtener_vacante(self, vacante_id: str, version_vacante: int) -> VacanteDTO | None:
        """Expone el registro del catálogo que respalda un resultado versionado."""
        return self._vacantes.get((vacante_id, version_vacante))

    def _recomendar_perfil(
        self, perfil: PerfilRecomendadorDTO, *, metodo: MetodoRecomendacion = MetodoRecomendacion.TFIDF,
    ) -> RecomendacionesDTO:
        solicitud = SolicitudRecomendacionDTO(
            solicitud_id=f"solicitud_{uuid4().hex}",
            perfil_id=perfil.perfil_id,
            version_perfil=perfil.version_perfil,
            vacantes_candidatas=self._candidatas,
            metodo=metodo,
            limite=5,
            aplicar_filtros_excluyentes=False,
        )
        datos_solicitud = solicitud.model_dump(mode="json")
        datos_perfil = perfil.model_dump(mode="json")
        if metodo == MetodoRecomendacion.TFIDF:
            resultado_ranking = self._tfidf.recomendar(datos_perfil, datos_solicitud)
        else:
            resultado_ranking = self._motor_semantico.recomendar(
                self._catalogo, self._huella, datos_perfil, datos_solicitud,
            )
        validar_referencias_rankings([resultado_ranking], [datos_solicitud])
        ranking = RankingDTO.model_validate(resultado_ranking)
        resultados = []
        for resultado in ranking.resultados:
            vacante = self._vacantes[(resultado.vacante_id, resultado.version_vacante)]
            resultados.append(VacanteRecomendadaDTO(
                **resultado.model_dump(),
                cargo=vacante.cargo,
                ubicacion=vacante.ubicacion,
                modalidad=vacante.modalidad,
                experiencia_minima_meses=vacante.experiencia_minima_meses,
                tipo_dato=vacante.tipo_dato,
            ))
        return RecomendacionesDTO(**ranking.model_dump(exclude={"resultados"}), resultados=resultados)

    def recomendar(
        self, perfil_extraido: PerfilDTO, *, metodo: MetodoRecomendacion = MetodoRecomendacion.TFIDF,
    ) -> RecomendacionesDTO:
        """Ranking programático; conserva perfiles identificados sin versión del prototipo previo."""
        if perfil_extraido.version_perfil is None and perfil_extraido.perfil_id:
            return self._recomendar_perfil(adaptar_perfil(perfil_extraido), metodo=metodo)
        return self._recomendar_perfil(self._perfiles.guardar(perfil_extraido), metodo=metodo)

    def confirmar_y_recomendar(
        self, borrador: PerfilDTO, *, metodo: MetodoRecomendacion = MetodoRecomendacion.TFIDF,
    ) -> RecomendacionesDTO:
        """El endpoint confirma una versión aunque el borrador traiga un ID provisional."""
        return self._recomendar_perfil(self._perfiles.guardar(borrador), metodo=metodo)

    def preparar_contexto(
        self, borrador: PerfilDTO, *, metodo: MetodoRecomendacion = MetodoRecomendacion.TFIDF,
    ) -> tuple[PerfilRecomendadorDTO, RecomendacionesDTO]:
        """Resuelve la versión confirmada para el asistente y la entrevista.

        Un perfil sin versión pero con ID conserva el uso programático anterior;
        la interfaz nueva siempre envía la versión devuelta por /recomendaciones.
        """
        if borrador.version_perfil is None:
            perfil = adaptar_perfil(borrador)
        else:
            guardado = self._perfiles.obtener(borrador.perfil_id or "", borrador.version_perfil)
            if guardado.documento.texto_entrada != declaracion_confirmada(borrador):
                raise VersionPerfilDesactualizada("El contenido no coincide con la versión confirmada del perfil.")
            perfil = guardado.perfil
        return perfil, self._recomendar_perfil(perfil, metodo=metodo)


_catalogo_activo: tuple[str, ServicioRecomendacion] | None = None


def _cargar_servicio(ruta: Path) -> ServicioRecomendacion:
    global _catalogo_activo
    try:
        documento = leer_json(ruta)
        registros = validar_vacantes(documento)
        if not registros:
            raise ValueError("El catálogo de vacantes está vacío.")
        huella = huella_catalogo(registros)
        if _catalogo_activo is None or _catalogo_activo[0] != huella:
            catalogo = LoteDTO[VacanteDTO].model_validate(documento)
            _catalogo_activo = huella, ServicioRecomendacion(
                catalogo.registros, obtener_almacen_perfiles(), obtener_motor_semantico(),
            )
        return _catalogo_activo[1]
    except ValueError as error:
        raise CatalogoNoDisponible("No se pudo cargar el catálogo de recomendaciones.") from error


def obtener_servicio_recomendacion() -> ServicioRecomendacion:
    ruta = settings.resolve_path(settings.catalogo_vacantes)
    with _cerrojo_catalogo:
        return _cargar_servicio(ruta)
