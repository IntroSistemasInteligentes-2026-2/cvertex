"""Adaptación y registro en memoria de perfiles confirmados para el MVP."""

import json
from dataclasses import dataclass
from threading import Lock
from uuid import uuid4

from app.domain.contratos_lote import VERSION_ESQUEMA, validar_documentos_entrada, validar_perfiles
from app.service.recomendacion.referencias_lote import validar_origen_perfiles

from app.domain.enums_recomendacion import Modalidad, OrigenDocumento, TipoDato
from app.domain.perfil_dto import PerfilDTO
from app.domain.recomendacion_dto import DocumentoEntradaDTO, PerfilRecomendadorDTO
from app.exceptions.recomendacion import PerfilNoEncontrado, PerfilNoRecomendable, VersionPerfilDesactualizada
from app.repository.temporalidad import RetencionTemporal
from app.utils.text import limpiar_texto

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


def _normalizar(texto: str | None) -> str:
    return " ".join(limpiar_texto(texto or "").split())


def _habilidades_confirmadas(habilidades: list[str]) -> list[str]:
    visibles = {}
    for valor in habilidades:
        habilidad = _normalizar(valor)
        if any(caracter.isalnum() for caracter in habilidad):
            visibles.setdefault(habilidad.casefold(), habilidad)
    if not visibles:
        raise PerfilNoRecomendable("Confirma al menos una habilidad útil antes de recomendar.")
    return list(visibles.values())


def componer_texto_perfil(
    cargo_objetivo: str | None, habilidades: list[str], descripcion_profesional: str | None = None
) -> str:
    """Construye una consulta fiel a los campos confirmados, en orden fijo."""
    bloques = (
        _normalizar(cargo_objetivo),
        ", ".join(_habilidades_confirmadas(habilidades)),
        _normalizar(descripcion_profesional),
    )
    return "\n".join(bloque for bloque in bloques if bloque)


def _modalidades(valores: list[str]) -> list[Modalidad]:
    modalidades = []
    for valor in valores:
        clave = _normalizar(valor).casefold()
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


def declaracion_confirmada(borrador: PerfilDTO) -> str:
    """Representación estable de los campos que respaldan una versión de perfil."""
    try:
        tipo = TipoDato(borrador.tipo_dato)
    except ValueError as error:
        raise PerfilNoRecomendable("Indica si el perfil contiene datos reales o ficticios.") from error
    return json.dumps({
        "cargo_objetivo": _normalizar(borrador.cargo_objetivo) or None,
        "habilidades": _habilidades_confirmadas(borrador.habilidades),
        "descripcion_profesional": _normalizar(borrador.descripcion_profesional) or None,
        "experiencia_texto": _normalizar(borrador.experiencia_texto) or None,
        "educacion_texto": _normalizar(borrador.educacion_texto) or None,
        "experiencia_meses": borrador.experiencia_meses,
        "ubicaciones_preferidas": list(dict.fromkeys(
            ubicacion for valor in borrador.ubicaciones_preferidas if (ubicacion := _normalizar(valor))
        )),
        "modalidades_preferidas": _modalidades(borrador.modalidades_preferidas),
        "tipo_dato": tipo,
    }, ensure_ascii=False, sort_keys=True)


@dataclass(frozen=True)
class PerfilGuardado:
    perfil: PerfilRecomendadorDTO
    documento: DocumentoEntradaDTO


class AlmacenPerfiles:
    """Conserva versiones confirmadas en memoria durante la retención configurada."""

    def __init__(self, retencion: RetencionTemporal | None = None) -> None:
        self._historial: dict[str, list[PerfilGuardado]] = {}
        self._expira_en: dict[str, float] = {}
        self._retencion = retencion or RetencionTemporal()
        self._cerrojo = Lock()

    def _limpiar_vencidos(self) -> None:
        ahora = self._retencion.ahora()
        for perfil_id, expiracion in list(self._expira_en.items()):
            if expiracion <= ahora:
                self._historial.pop(perfil_id, None)
                self._expira_en.pop(perfil_id, None)

    def limpiar_vencidos(self) -> int:
        with self._cerrojo:
            antes = len(self._historial)
            self._limpiar_vencidos()
            return antes - len(self._historial)

    def guardar(self, borrador: PerfilDTO) -> PerfilRecomendadorDTO:
        try:
            tipo = TipoDato(borrador.tipo_dato)
        except ValueError as error:
            raise PerfilNoRecomendable("Indica si el perfil contiene datos reales o ficticios.") from error

        habilidades = _habilidades_confirmadas(borrador.habilidades)
        cargo = _normalizar(borrador.cargo_objetivo)
        descripcion = _normalizar(borrador.descripcion_profesional)
        ubicaciones = list(dict.fromkeys(
            ubicacion for valor in borrador.ubicaciones_preferidas if (ubicacion := _normalizar(valor))
        ))
        modalidades = _modalidades(borrador.modalidades_preferidas)
        texto = componer_texto_perfil(cargo, habilidades, descripcion)
        declaracion = declaracion_confirmada(borrador)

        with self._cerrojo:
            self._limpiar_vencidos()
            historial = []
            if borrador.version_perfil is None:
                perfil_id = f"perfil_{uuid4().hex}"
            else:
                perfil_id = borrador.perfil_id or ""
                historial = self._historial.get(perfil_id)
                if historial is None:
                    raise PerfilNoEncontrado("El perfil ya no está disponible. Confirma los datos como un perfil nuevo.")
                anterior = historial[-1]
                version_actual = anterior.perfil.version_perfil
                if borrador.version_perfil <= version_actual and anterior.documento.texto_entrada == declaracion:
                    self._expira_en[perfil_id] = self._retencion.ahora() + self._retencion.segundos
                    return anterior.perfil.model_copy(deep=True)
                if borrador.version_perfil != version_actual:
                    raise VersionPerfilDesactualizada("Otra edición cambió el perfil. Revisa sus datos antes de guardar.")

            documento = DocumentoEntradaDTO(
                documento_id=f"documento_{uuid4().hex}",
                origen=OrigenDocumento.TEXTO,
                archivo_uri=None,
                texto_entrada=declaracion,
                tipo_dato=tipo,
            )
            perfil = PerfilRecomendadorDTO(
                perfil_id=perfil_id,
                version_perfil=len(historial) + 1,
                documento_id=documento.documento_id,
                texto_perfil=texto,
                habilidades=habilidades,
                experiencia_meses=borrador.experiencia_meses,
                ubicaciones_preferidas=ubicaciones,
                modalidades_preferidas=modalidades,
                tipo_dato=tipo,
            )
            perfiles = validar_perfiles({"version_esquema": VERSION_ESQUEMA, "registros": [perfil.model_dump(mode="json")]})
            documentos = validar_documentos_entrada({
                "version_esquema": VERSION_ESQUEMA, "registros": [documento.model_dump(mode="json")],
            })
            validar_origen_perfiles(perfiles, documentos)
            historial.append(PerfilGuardado(perfil, documento))
            self._historial[perfil_id] = historial
            self._expira_en[perfil_id] = self._retencion.ahora() + self._retencion.segundos
            return perfil.model_copy(deep=True)

    def obtener(self, perfil_id: str, version: int) -> PerfilGuardado:
        """Resuelve una versión exacta y su documento para consumidores Python."""
        with self._cerrojo:
            self._limpiar_vencidos()
            historial = self._historial.get(perfil_id, [])
            if not 1 <= version <= len(historial):
                raise PerfilNoEncontrado("La versión de perfil no está disponible en este proceso.")
            entrada = historial[version - 1]
            self._expira_en[perfil_id] = self._retencion.ahora() + self._retencion.segundos
            return PerfilGuardado(entrada.perfil.model_copy(deep=True), entrada.documento.model_copy(deep=True))
