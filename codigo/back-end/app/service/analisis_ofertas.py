"""Análisis de una oferta temporal frente a una versión de perfil."""

from datetime import UTC, datetime
from uuid import uuid4

from app.service.recomendacion.requisitos_lote import VERSION_POLITICA, comprobar_requisitos
from app.domain.similitud_semantica_dto import SimilitudPar

from app.domain.oferta_externa_dto import (
    AdvertenciaAnalisis, AdvertenciaDatosDTO, AdvertenciaTruncamientoDTO,
    AnalisisOfertaDTO, OfertaAnalizadaDTO, SolicitudAnalisisOfertaDTO,
)
from app.domain.recomendacion_dto import ComprobacionRequisitoDTO
from app.service.recomendacion.motor_semantico import MotorSemantico
from app.service.recomendacion.perfiles import AlmacenPerfiles


def _advertencias(oferta: OfertaAnalizadaDTO, similitud: SimilitudPar) -> list[AdvertenciaAnalisis]:
    avisos: list[AdvertenciaAnalisis] = []
    if not oferta.habilidades_requeridas:
        avisos.append(AdvertenciaDatosDTO(
            codigo="habilidades_no_indicadas", campo="oferta.habilidades_requeridas",
        ))
    if oferta.experiencia_minima_meses is None:
        avisos.append(AdvertenciaDatosDTO(
            codigo="experiencia_minima_no_indicada", campo="oferta.experiencia_minima_meses",
        ))
    if oferta.fuente is not None:
        avisos.append(AdvertenciaDatosDTO(codigo="fuente_no_verificada", campo="oferta.fuente"))

    limite = similitud.configuracion.maximo_tokens
    longitudes = {"perfil": similitud.tokens_perfil, "oferta": similitud.tokens_oferta}
    for campo, longitud in longitudes.items():
        if longitud > limite:
            avisos.append(AdvertenciaTruncamientoDTO(
                campo=campo, tokens_originales=longitud, limite_tokens=limite,
            ))
    return avisos


def analizar_oferta(
    solicitud: SolicitudAnalisisOfertaDTO, almacen: AlmacenPerfiles, motor: MotorSemantico,
) -> AnalisisOfertaDTO:
    referencia = solicitud.perfil
    perfil = almacen.obtener(referencia.perfil_id, referencia.version_perfil).perfil
    datos_perfil = perfil.model_dump(mode="json")
    oferta = solicitud.oferta
    datos_oferta = {
        "cargo": oferta.cargo,
        "texto_vacante": oferta.descripcion,
        "habilidades_requeridas": oferta.habilidades_requeridas,
        "experiencia_minima_meses": oferta.experiencia_minima_meses,
    }
    similitud = motor.comparar(datos_perfil, datos_oferta)
    comprobaciones = comprobar_requisitos(datos_perfil, datos_oferta)
    oferta_analizada = OfertaAnalizadaDTO(
        cargo=oferta.cargo,
        descripcion=oferta.descripcion,
        habilidades_requeridas=[c["valor_requerido"] for c in comprobaciones if c["requisito"] == "habilidad"],
        experiencia_minima_meses=oferta.experiencia_minima_meses,
        fuente=oferta.fuente,
    )
    return AnalisisOfertaDTO(
        perfil=referencia,
        oferta_temporal_id=f"oferta_ext_{uuid4().hex}",
        oferta_analizada=oferta_analizada,
        modelo=similitud.configuracion.modelo,
        version_modelo=similitud.configuracion.version_modelo,
        version_politica=VERSION_POLITICA,
        puntaje_similitud=similitud.puntaje,
        comprobaciones_requisitos=[ComprobacionRequisitoDTO.model_validate(c) for c in comprobaciones],
        advertencias=_advertencias(oferta_analizada, similitud),
        fecha_ejecucion=datetime.now(UTC),
    )
