from enum import StrEnum


class MetodoRecomendacion(StrEnum):
    TFIDF = "tfidf"
    EMBEDDINGS = "embeddings"
    EMBEDDINGS_CON_REQUISITOS = "embeddings_con_requisitos"


class Modalidad(StrEnum):
    REMOTO = "remoto"
    PRESENCIAL = "presencial"
    HIBRIDO = "hibrido"
    NO_ESPECIFICADO = "no_especificado"


class EstadoRequisito(StrEnum):
    CUMPLE = "cumple"
    NO_CUMPLE = "no_cumple"
    SIN_EVIDENCIA = "sin_evidencia"


class TipoDato(StrEnum):
    REAL = "real"
    FICTICIO = "ficticio"


class OrigenDocumento(StrEnum):
    PDF = "pdf"
    TEXTO = "texto"


class MovimientoRanking(StrEnum):
    ENTRA = "entra"
    SALE = "sale"
    SUBE = "sube"
    BAJA = "baja"
