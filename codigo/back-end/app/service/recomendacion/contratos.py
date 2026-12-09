"""Lectura y validación estructural de los archivos JSON de CVertex."""

import json
import re
from collections.abc import Callable, Mapping
from datetime import date, datetime
from functools import partial
from math import isfinite
from pathlib import Path
from typing import Any

from app.domain.enums_recomendacion import (
    EstadoRequisito, MetodoRecomendacion, Modalidad, OrigenDocumento, TipoDato,
)
from app.domain.recomendacion_dto import VERSION_ESQUEMA
from app.exceptions.recomendacion import ErrorValidacion

Registro = dict[str, Any]
Validador = Callable[[Any, str], object]

METODOS = tuple(m.value for m in MetodoRecomendacion)
MODALIDADES = tuple(m.value for m in Modalidad)
ESTADOS_REQUISITO = tuple(e.value for e in EstadoRequisito)


def _constante_invalida(constante: str) -> Any:
    raise ValueError(f"{constante} no es un número JSON válido")


def leer_json(ruta: str | Path) -> Any:
    """Lee JSON UTF-8 y conserva el archivo y la ubicación de los errores."""
    archivo = Path(ruta)
    try:
        return json.loads(
            archivo.read_text(encoding="utf-8"),
            parse_constant=_constante_invalida,
        )
    except UnicodeDecodeError as error:
        raise ErrorValidacion("codificacion_invalida", str(archivo), "Se esperaba UTF-8.") from error
    except OSError as error:
        raise ErrorValidacion("lectura_fallida", str(archivo), str(error)) from error
    except json.JSONDecodeError as error:
        ubicacion = f"{archivo} (línea {error.lineno}, columna {error.colno})"
        raise ErrorValidacion("json_invalido", ubicacion, error.msg) from error
    except ValueError as error:
        raise ErrorValidacion("json_invalido", str(archivo), str(error)) from error


def _objeto(valor: Any, ruta: str) -> Registro:
    if not isinstance(valor, dict):
        raise ErrorValidacion("tipo_invalido", ruta, "Se esperaba un objeto JSON.")
    return valor


def _lista(valor: Any, ruta: str) -> list[Any]:
    if not isinstance(valor, list):
        raise ErrorValidacion("tipo_invalido", ruta, "Se esperaba una lista.")
    return valor


def _campo(registro: Registro, nombre: str, ruta: str) -> Any:
    if nombre not in registro:
        raise ErrorValidacion("campo_ausente", f"{ruta}.{nombre}", "El campo es obligatorio.")
    return registro[nombre]


def _campos(valor: Any, ruta: str, reglas: Mapping[str, Validador]) -> Registro:
    registro = _objeto(valor, ruta)
    for nombre, validar in reglas.items():
        validar(_campo(registro, nombre, ruta), f"{ruta}.{nombre}")
    return registro


def _texto(valor: Any, ruta: str) -> None:
    if not isinstance(valor, str):
        raise ErrorValidacion("tipo_invalido", ruta, "Se esperaba una cadena.")
    if not valor.strip():
        raise ErrorValidacion("texto_vacio", ruta, "La cadena debe contener texto.")


def _entero(valor: Any, ruta: str, *, minimo: int, maximo: int | None = None) -> None:
    if type(valor) is not int:
        raise ErrorValidacion("tipo_invalido", ruta, "Se esperaba un entero.")
    if valor < minimo or (maximo is not None and valor > maximo):
        rango = f"entre {minimo} y {maximo}" if maximo is not None else f"mayor o igual que {minimo}"
        raise ErrorValidacion("fuera_de_rango", ruta, f"Se esperaba un entero {rango}.")


def _booleano(valor: Any, ruta: str) -> None:
    if type(valor) is not bool:
        raise ErrorValidacion("tipo_invalido", ruta, "Se esperaba un booleano.")


def _categoria(valor: Any, ruta: str, *, permitidas: tuple[str, ...]) -> None:
    _texto(valor, ruta)
    if valor not in permitidas:
        opciones = ", ".join(permitidas)
        raise ErrorValidacion("categoria_invalida", ruta, f"Valores admitidos: {opciones}.")


def _fecha(valor: Any, ruta: str) -> None:
    _texto(valor, ruta)
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", valor) is None:
            raise ValueError
        date.fromisoformat(valor)
    except ValueError:
        raise ErrorValidacion("fecha_invalida", ruta, "Se esperaba una fecha válida YYYY-MM-DD.") from None


def _fecha_con_zona(valor: Any, ruta: str) -> None:
    _texto(valor, ruta)
    try:
        fecha = datetime.fromisoformat(valor)
        if "T" not in valor or fecha.utcoffset() is None:
            raise ValueError
    except ValueError:
        raise ErrorValidacion("fecha_invalida", ruta, "Se esperaba fecha y hora ISO 8601 con zona.") from None


def _es_numero_finito(valor: Any) -> bool:
    return type(valor) is int or (type(valor) is float and isfinite(valor))


def _puntaje_similitud(valor: Any, ruta: str) -> None:
    if not _es_numero_finito(valor):
        raise ErrorValidacion("tipo_invalido", ruta, "Se esperaba un número finito.")
    if not -1 <= valor <= 1:
        raise ErrorValidacion("fuera_de_rango", ruta, "El puntaje debe estar entre -1 y 1.")


def _valor_comprobacion(valor: Any, ruta: str) -> None:
    if valor is not None and not isinstance(valor, str) and not _es_numero_finito(valor):
        raise ErrorValidacion("tipo_invalido", ruta, "Se esperaba una cadena, un número finito o null.")


def _admite_null(validar: Validador) -> Validador:
    def validar_valor(valor: Any, ruta: str) -> None:
        if valor is not None:
            validar(valor, ruta)

    return validar_valor


def _lista_de(validar: Validador) -> Validador:
    def validar_elementos(valor: Any, ruta: str) -> None:
        for indice, elemento in enumerate(_lista(valor, ruta)):
            validar(elemento, f"{ruta}[{indice}]")

    return validar_elementos


def _unicos(registros: list[Registro], clave: tuple[str, ...], ruta: str) -> None:
    vistos = set()
    for indice, registro in enumerate(registros):
        valores = tuple(registro[campo] for campo in clave)
        if valores in vistos:
            raise ErrorValidacion("duplicado", f"{ruta}[{indice}]", f"Clave {clave} repetida: {valores}.")
        vistos.add(valores)


def _validar_archivo(
    documento: Any,
    validar_registro: Validador,
    clave: tuple[str, ...],
) -> list[Registro]:
    contenedor = _objeto(documento, "$")
    version = _campo(contenedor, "version_esquema", "$")
    if version != VERSION_ESQUEMA:
        raise ErrorValidacion(
            "version_esquema_no_admitida", "$.version_esquema", f"Se esperaba {VERSION_ESQUEMA}."
        )
    registros = _lista(_campo(contenedor, "registros", "$"), "$.registros")
    _lista_de(validar_registro)(registros, "$.registros")
    _unicos(registros, clave, "$.registros")
    return registros


_VERSION = partial(_entero, minimo=1)
_MESES = _admite_null(partial(_entero, minimo=0))
_TIPO_DATO = partial(_categoria, permitidas=tuple(t.value for t in TipoDato))
_MODALIDAD = partial(_categoria, permitidas=MODALIDADES)
_METODO = partial(_categoria, permitidas=METODOS)
_PERFIL = {"perfil_id": _texto, "version_perfil": _VERSION}
_VACANTE = {"vacante_id": _texto, "version_vacante": _VERSION}
_DOCUMENTO = {
    "documento_id": _texto,
    "origen": partial(_categoria, permitidas=tuple(o.value for o in OrigenDocumento)),
    "archivo_uri": _admite_null(_texto),
    "texto_entrada": _admite_null(_texto),
    "tipo_dato": _TIPO_DATO,
}
_CAMPOS_PERFIL = {
    **_PERFIL,
    "documento_id": _texto,
    "texto_perfil": _texto,
    "habilidades": _lista_de(_texto),
    "experiencia_meses": _MESES,
    "ubicaciones_preferidas": _lista_de(_texto),
    "modalidades_preferidas": _lista_de(_MODALIDAD),
    "tipo_dato": _TIPO_DATO,
}
_CAMPOS_VACANTE = {
    **_VACANTE,
    "cargo": _texto,
    "texto_vacante": _texto,
    "habilidades_requeridas": _lista_de(_texto),
    "experiencia_minima_meses": _MESES,
    "ubicacion": _admite_null(_texto),
    "modalidad": _MODALIDAD,
    "fuente_url": _admite_null(_texto),
    "fecha_consulta": _fecha,
    "tipo_dato": _TIPO_DATO,
}
_SOLICITUD = {
    "solicitud_id": _texto,
    **_PERFIL,
    "vacantes_candidatas": _lista_de(partial(_campos, reglas=_VACANTE)),
    "metodo": _METODO,
    "limite": partial(_entero, minimo=1, maximo=5),
    "aplicar_filtros_excluyentes": _booleano,
}
_COMPROBACION = {
    "requisito": _texto,
    "estado": partial(_categoria, permitidas=ESTADOS_REQUISITO),
    "valor_perfil": _valor_comprobacion,
    "valor_requerido": _valor_comprobacion,
}
_RESULTADO = {
    **_VACANTE,
    "posicion": _VERSION,
    "puntaje_similitud": _puntaje_similitud,
    "comprobaciones_requisitos": _lista_de(partial(_campos, reglas=_COMPROBACION)),
}
_RANKING = {
    "ejecucion_id": _texto,
    "solicitud_id": _texto,
    **_PERFIL,
    "metodo": _METODO,
    "version_modelo": _texto,
    "version_politica": _texto,
    "fecha_ejecucion": _fecha_con_zona,
    "vacantes_candidatas": _SOLICITUD["vacantes_candidatas"],
    "resultados": _lista_de(partial(_campos, reglas=_RESULTADO)),
}
_ETIQUETA = {
    **_PERFIL,
    **_VACANTE,
    "evaluador_id": _texto,
    "relevancia": partial(_entero, minimo=0, maximo=2),
    "justificacion": _texto,
}


def _documento_entrada(valor: Any, ruta: str) -> None:
    registro = _campos(valor, ruta, _DOCUMENTO)
    if registro["origen"] == "pdf":
        requerido, nulo = "archivo_uri", "texto_entrada"
    else:
        requerido, nulo = "texto_entrada", "archivo_uri"
    if registro[requerido] is None:
        raise ErrorValidacion("valor_invalido", f"{ruta}.{requerido}", "El origen exige este valor.")
    if registro[nulo] is not None:
        raise ErrorValidacion("valor_invalido", f"{ruta}.{nulo}", "El origen exige null en este campo.")


def _vacante(valor: Any, ruta: str) -> None:
    registro = _campos(valor, ruta, _CAMPOS_VACANTE)
    if registro["tipo_dato"] == "real" and registro["fuente_url"] is None:
        raise ErrorValidacion("valor_invalido", f"{ruta}.fuente_url", "Una vacante real requiere fuente.")


def _solicitud(valor: Any, ruta: str) -> None:
    registro = _campos(valor, ruta, _SOLICITUD)
    _unicos(registro["vacantes_candidatas"], tuple(_VACANTE), f"{ruta}.vacantes_candidatas")


def _ranking(valor: Any, ruta: str) -> None:
    registro = _campos(valor, ruta, _RANKING)
    _unicos(registro["vacantes_candidatas"], tuple(_VACANTE), f"{ruta}.vacantes_candidatas")
    resultados = registro["resultados"]
    _unicos(resultados, ("posicion",), f"{ruta}.resultados")
    _unicos(resultados, tuple(_VACANTE), f"{ruta}.resultados")
    if resultados and min(resultado["posicion"] for resultado in resultados) != 1:
        raise ErrorValidacion("posicion_inicial_invalida", f"{ruta}.resultados", "Las posiciones comienzan en 1.")


def validar_documentos_entrada(documento: Any) -> list[Registro]:
    """Valida los documentos de origen del perfil y devuelve los registros."""
    return _validar_archivo(documento, _documento_entrada, ("documento_id",))


def validar_perfiles(documento: Any) -> list[Registro]:
    """Valida perfiles identificados por ID y versión."""
    return _validar_archivo(documento, partial(_campos, reglas=_CAMPOS_PERFIL), tuple(_PERFIL))


def validar_vacantes(documento: Any) -> list[Registro]:
    """Valida vacantes identificadas por ID y versión."""
    return _validar_archivo(documento, _vacante, tuple(_VACANTE))


def validar_solicitudes(documento: Any) -> list[Registro]:
    """Valida solicitudes de archivo, incluida una lista explícita sin candidatos."""
    return _validar_archivo(documento, _solicitud, ("solicitud_id",))


def validar_rankings(documento: Any) -> list[Registro]:
    """Valida el formato de ejecución que comparten los tres métodos."""
    return _validar_archivo(documento, _ranking, ("ejecucion_id",))


def validar_etiquetas(documento: Any, *, consenso: bool = False) -> list[Registro]:
    """Valida juicios individuales o de consenso sobre pares versionados."""
    registros = _validar_archivo(
        documento,
        partial(_campos, reglas=_ETIQUETA),
        (*_PERFIL, *_VACANTE, "evaluador_id"),
    )
    for indice, registro in enumerate(registros):
        if (registro["evaluador_id"] == "consenso") != consenso:
            raise ErrorValidacion(
                "evaluador_invalido",
                f"$.registros[{indice}].evaluador_id",
                "El identificador consenso se usa exclusivamente en el archivo de consenso.",
            )
    return registros
