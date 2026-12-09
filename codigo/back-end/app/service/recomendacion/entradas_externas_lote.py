"""Diagnóstico de perfiles y vacantes externas sin transformar su contenido."""

from app.domain.diagnostico_dto import TipoEntrada, Severidad, Incidencia, Diagnostico

import re
from collections import Counter
from collections.abc import Iterator, Mapping
from datetime import date
from pathlib import Path
from typing import NamedTuple

from app.domain.contratos_lote import (
    VERSION_ESQUEMA,
    Registro,
    _CAMPOS_PERFIL,
    _CAMPOS_VACANTE,
    leer_json,
    validar_documentos_entrada,
    validar_perfiles,
    validar_vacantes,
)
from app.exceptions.recomendacion import ErrorValidacion
from app.service.recomendacion.referencias_lote import validar_origen_perfiles


_MENSAJES = {
    "campo_ausente": "Falta un campo obligatorio.",
    "tipo_invalido": "El valor no tiene el tipo exigido por el contrato.",
    "texto_vacio": "Se esperaba texto no vacío.",
    "categoria_invalida": "El valor está fuera del catálogo permitido.",
    "fuera_de_rango": "El valor está fuera del rango admitido.",
    "fecha_invalida": "Se esperaba una fecha válida en formato YYYY-MM-DD.",
    "valor_invalido": "El valor incumple una condición del contrato.",
}
_LECTURA = {
    "json_invalido": "El contenido no es JSON válido.",
    "codificacion_invalida": "Se esperaba un archivo UTF-8.",
    "lectura_fallida": "El archivo indicado no se pudo leer.",
}
_REQUISITO_TEXTO = re.compile(
    r"\b(?:minimum qualifications|required qualifications|preferred qualifications|must have|"
    r"the successful candidate|requisitos (?:mínimos|obligatorios)|candidato (?:ideal|seleccionado)|"
    r"degree required|from a (?:reputed|recognized|accredited) university|"
    r"licenciatura (?:obligatoria|requerida))\b",
    re.IGNORECASE,
)
_DURACION_POSITIVA = (
    r"(?:[1-9]\d*(?:[.,]\d+)?|one|two|three|four|five|six|seven|eight|nine|ten|un[oa]?|dos|"
    r"tres|cuatro|cinco|seis|siete|ocho|nueve|diez)\s*\+?\s*(?:years?|months?|años?|meses?)\b"
)
_MINIMO_TEXTO = re.compile(
    r"\b(?:at least|minimum(?: of)?|al menos|m[ií]nimo(?: de)?)\s+" + _DURACION_POSITIVA,
    re.IGNORECASE,
)
_DURACION_REQUERIDA = re.compile(
    r"\b" + _DURACION_POSITIVA
    + r"[^.!?\r\n]{0,75}\b(?:experience|experiencia)\b[^.!?\r\n]{0,55}\b(?:required|obligatori[oa]|requerid[oa])\b",
    re.IGNORECASE,
)
_ACCION = re.compile(
    r"^\s*(?:developed|implemented|led|achieved|reduced|increased|managed|created|designed|"
    r"responsible for|desarrollé|implementé|lideré|logré|reduje|diseñé|responsable de)\b",
    re.IGNORECASE,
)


class _Hallazgo(NamedTuple):
    campo: str
    codigo: str
    severidad: Severidad
    descripcion: str


def _extraer_registros(documento: object) -> tuple[str, list[object], list[_Hallazgo]]:
    if isinstance(documento, list):
        return "lista_externa", documento, [
            _Hallazgo("$", "contenedor_ausente", "error", "La lista externa carece del contenedor CVertex.")
        ]
    if not isinstance(documento, dict):
        return "raiz_invalida", [], [
            _Hallazgo("$", "tipo_invalido", "error", "Se esperaba un objeto JSON o una lista externa.")
        ]
    if "registros" not in documento and "version_esquema" not in documento:
        return "objeto_individual", [documento], [
            _Hallazgo("$", "contenedor_ausente", "error", "El objeto individual carece del contenedor CVertex.")
        ]

    hallazgos = []
    if "version_esquema" not in documento:
        hallazgos.append(_Hallazgo("version_esquema", "campo_ausente", "error", _MENSAJES["campo_ausente"]))
    elif documento["version_esquema"] != VERSION_ESQUEMA:
        hallazgos.append(_Hallazgo(
            "version_esquema", "version_esquema_no_admitida", "error", f"Se esperaba la versión {VERSION_ESQUEMA}."
        ))
    if "registros" not in documento:
        hallazgos.append(_Hallazgo("registros", "campo_ausente", "error", _MENSAJES["campo_ausente"]))
    elif not isinstance(documento["registros"], list):
        hallazgos.append(_Hallazgo("registros", "tipo_invalido", "error", "Se esperaba una lista de registros."))
    registros = documento.get("registros")
    return "contenedor", registros if isinstance(registros, list) else [], hallazgos


def _campo_contractual(campo: str, codigo: str) -> _Hallazgo:
    mensaje = _MENSAJES.get(codigo, "El valor incumple el contrato.")
    if campo == "tipo_dato":
        mensaje = "La clasificación debe estar respaldada y ser «real» o «ficticio»."
    if campo == "fuente_url" and codigo == "valor_invalido":
        mensaje = "Una vacante real requiere una fuente declarada."
    return _Hallazgo(campo, codigo, "error", mensaje)


def _validar_registro(registro: Registro, tipo: TipoEntrada) -> Iterator[_Hallazgo]:
    validar = validar_perfiles if tipo == "perfiles" else validar_vacantes
    try:
        validar({"version_esquema": VERSION_ESQUEMA, "registros": [registro]})
    except ErrorValidacion as error:
        primer_error = error
    else:
        return

    # La validación de lote se detiene en el primer error. Las reglas de campo
    # del mismo módulo permiten continuar y registrar los demás.
    reglas = _CAMPOS_PERFIL if tipo == "perfiles" else _CAMPOS_VACANTE
    hay_error_de_campo = False
    for campo, regla in reglas.items():
        if campo not in registro:
            hay_error_de_campo = True
            yield _campo_contractual(campo, "campo_ausente")
            continue
        try:
            regla(registro[campo], campo)
        except ErrorValidacion as error:
            hay_error_de_campo = True
            yield _campo_contractual(error.ruta, error.codigo)
    if not hay_error_de_campo:
        campo = primer_error.ruta.removeprefix("$.registros[0].")
        yield _campo_contractual(campo, primer_error.codigo)
    elif tipo == "vacantes" and registro.get("tipo_dato") == "real" and "fuente_url" in registro:
        # El chequeo cruzado de la vacante se alcanza después de los campos.
        if registro["fuente_url"] is None:
            yield _campo_contractual("fuente_url", "valor_invalido")


def _fecha_periodo(valor: object) -> date | None:
    if not isinstance(valor, str) or not re.fullmatch(r"\d{4}-\d{2}(?:-\d{2})?", valor):
        return None
    try:
        return date.fromisoformat(valor if len(valor) == 10 else valor + "-01")
    except ValueError:
        return None


def _revisar_periodos(registro: Registro) -> Iterator[_Hallazgo]:
    if "periodos_laborales" not in registro:
        return
    periodos = registro["periodos_laborales"]
    if not isinstance(periodos, list) or not periodos:
        yield _Hallazgo("periodos_laborales", "periodos_sin_evidencia", "revision",
                        "No hay una lista no vacía de intervalos laborales.")
        return

    corte = _fecha_periodo(registro.get("fecha_corte"))
    if registro.get("fecha_corte") is not None and corte is None:
        yield _Hallazgo("fecha_corte", "fecha_corte_invalida", "revision",
                        "La fecha de corte no es una fecha ISO admitida.")
    definidos = []
    abiertos = []
    for indice, periodo in enumerate(periodos):
        campo = f"periodos_laborales[{indice}]"
        if not isinstance(periodo, dict) or "inicio" not in periodo or "fin" not in periodo:
            yield _Hallazgo(campo, "periodo_incompleto", "revision", "El intervalo requiere inicio y fin explícitos.")
            continue
        inicio = _fecha_periodo(periodo["inicio"])
        fin_declarado = periodo["fin"]
        abierto = fin_declarado is None or (
            isinstance(fin_declarado, str)
            and fin_declarado.strip().casefold() in {"actualidad", "presente", "present"}
        )
        if abierto and corte is None:
            yield _Hallazgo(f"{campo}.fin", "periodo_abierto_sin_corte", "revision",
                            "Un periodo abierto requiere una fecha de corte confirmada.")
            if inicio is not None:
                abiertos.append((inicio, indice))
        fin = corte if abierto else _fecha_periodo(fin_declarado)
        if inicio is None or (not abierto and fin is None) or (fin is not None and fin <= inicio):
            yield _Hallazgo(campo, "periodo_invalido", "revision",
                            "El intervalo requiere fechas válidas y un fin posterior al inicio.")
        elif fin is not None:
            definidos.append((inicio, fin, indice))

    fin_anterior = date.min
    for inicio, fin, indice in sorted(definidos):
        if inicio < fin_anterior:
            yield _Hallazgo(f"periodos_laborales[{indice}]", "periodos_solapados", "advertencia",
                            "El intervalo se solapa con otro. Revise la evidencia antes de sumar duraciones.")
        fin_anterior = max(fin_anterior, fin)
    for inicio, indice in abiertos:
        if any(desde <= inicio < hasta for desde, hasta, _ in definidos):
            yield _Hallazgo(f"periodos_laborales[{indice}]", "posible_solapamiento_abierto", "advertencia",
                            "El periodo abierto inicia dentro de otro intervalo. Falta confirmar su corte.")


def _estado_experiencia(registro: Registro, campo: str) -> str:
    if campo not in registro:
        return "ausente"
    valor = registro[campo]
    if valor is None:
        return "desconocida"
    if type(valor) is not int or valor < 0:
        return "invalida"
    return "cero" if valor == 0 else "positiva"


def _calidad(registro: Registro, tipo: TipoEntrada, estado: str) -> Iterator[_Hallazgo]:
    es_perfil = tipo == "perfiles"
    experiencia = "experiencia_meses" if es_perfil else "experiencia_minima_meses"
    habilidades = "habilidades" if es_perfil else "habilidades_requeridas"
    if estado == "positiva" and registro[experiencia] >= 240:
        yield _Hallazgo(experiencia, "experiencia_atipica", "advertencia",
                        "El valor alcanza 240 meses. Revise la unidad y el fragmento que lo sustenta.")
    if es_perfil:
        for campo in ("educacion_texto", "experiencia_texto", "texto_perfil"):
            texto = registro.get(campo)
            if isinstance(texto, str) and (_REQUISITO_TEXTO.search(texto) or _MINIMO_TEXTO.search(texto)):
                yield _Hallazgo(campo, "posible_requisito_vacante", "advertencia",
                                "Hay lenguaje de requisitos. Revise si el texto describe al candidato.")
        yield from _revisar_periodos(registro)
        if estado in ("cero", "positiva") and "periodos_laborales" not in registro:
            yield _Hallazgo(experiencia, "experiencia_sin_periodos", "revision",
                            "El valor declarado requiere evidencia. La entrada no aporta intervalos estructurados.")
    elif estado == "cero":
        texto = registro.get("texto_vacante")
        if isinstance(texto, str) and (_MINIMO_TEXTO.search(texto) or _DURACION_REQUERIDA.search(texto)):
            yield _Hallazgo(experiencia, "cero_frente_a_minimo_textual", "advertencia",
                            "El texto menciona un mínimo. Revise su alcance antes de usar el cero declarado.")

    lista = registro.get(habilidades)
    if isinstance(lista, list):
        for indice, habilidad in enumerate(lista):
            if isinstance(habilidad, str) and (len(habilidad.split()) > 8 or _ACCION.search(habilidad)):
                yield _Hallazgo(f"{habilidades}[{indice}]", "habilidad_posible_frase", "advertencia",
                                "La entrada puede ser un logro, una responsabilidad o una frase extensa.")


def _procedencia(
    registro: Registro, tipo: TipoEntrada, documentos: Mapping[str, Registro] | None
) -> Iterator[_Hallazgo]:
    if tipo == "vacantes":
        if registro.get("tipo_dato") not in ("real", "ficticio") and registro.get("fuente_url") is None:
            yield _Hallazgo("fuente_url", "procedencia_por_confirmar", "revision",
                            "Confirme la fuente y la clasificación antes de incorporar esta vacante.")
        return
    clave = registro.get("documento_id")
    if not isinstance(clave, str) or not clave.strip():
        return
    if documentos is None:
        yield _Hallazgo("documento_id", "origen_no_verificado", "revision",
                        "Hay una referencia declarada. Falta un lote de documentos para comprobarla.")
        return
    origen = documentos.get(clave)
    try:
        validar_origen_perfiles([registro], [origen] if origen is not None else [])
    except ErrorValidacion as error:
        yield _Hallazgo("documento_id", error.codigo, "error",
                        "La referencia no se encuentra en el lote de documentos de origen.")


def diagnosticar_documento(
    documento: object,
    tipo: TipoEntrada,
    *,
    conjunto: str | None = None,
    documentos_entrada: object = None,
) -> Diagnostico:
    """Inspecciona JSON en memoria. Use un nombre de conjunto sin datos personales."""
    if tipo not in ("perfiles", "vacantes"):
        raise ValueError("El tipo debe ser «perfiles» o «vacantes».")
    etiqueta = conjunto or tipo
    formato, registros, generales = _extraer_registros(documento)
    documentos = None
    if tipo == "perfiles" and documentos_entrada is not None:
        try:
            documentos = {r["documento_id"]: r for r in validar_documentos_entrada(documentos_entrada)}
        except ErrorValidacion as error:
            generales.append(_Hallazgo(
                "documentos_entrada", error.codigo, "error", "El lote de documentos de origen incumple el contrato."
            ))
    incidencias = [Incidencia(*h, etiqueta) for h in generales]
    estados = Counter()
    alias: dict[str, str] = {}
    vistos: set[tuple[str, int]] = set()
    campo_id, campo_version, campo_experiencia = (
        ("perfil_id", "version_perfil", "experiencia_meses") if tipo == "perfiles"
        else ("vacante_id", "version_vacante", "experiencia_minima_meses")
    )
    for indice, registro in enumerate(registros):
        if not isinstance(registro, dict):
            incidencias.append(Incidencia("$", "tipo_invalido", "error",
                                          "Se esperaba un objeto por registro.", etiqueta, indice))
            continue
        id_original = registro.get(campo_id)
        id_publicable = None
        if isinstance(id_original, str) and id_original.strip():
            id_publicable = alias.setdefault(id_original, f"registro_{len(alias) + 1:05d}")
        valor_version = registro.get(campo_version)
        version = valor_version if type(valor_version) is int else None
        hallazgos = list(_validar_registro(registro, tipo))
        if id_publicable is not None and version is not None and version >= 1:
            clave = (id_publicable, version)
            if clave in vistos:
                hallazgos.append(_Hallazgo(campo_id, "duplicado", "error", "El par ID y versión ya apareció."))
            vistos.add(clave)
        estado = _estado_experiencia(registro, campo_experiencia)
        estados[estado] += 1
        hallazgos.extend(_calidad(registro, tipo, estado))
        hallazgos.extend(_procedencia(registro, tipo, documentos))
        incidencias.extend(Incidencia(*h, etiqueta, indice, id_publicable, version) for h in hallazgos)
    return Diagnostico(etiqueta, tipo, formato, len(registros), tuple(incidencias), dict(estados))


def diagnosticar_archivo(
    ruta: str | Path,
    tipo: TipoEntrada,
    *,
    conjunto: str | None = None,
    documentos_entrada: object = None,
) -> Diagnostico:
    """Lee un archivo sin escribirlo y devuelve únicamente incidencias y conteos."""
    if tipo not in ("perfiles", "vacantes"):
        raise ValueError("El tipo debe ser «perfiles» o «vacantes».")
    try:
        contenido = leer_json(ruta)
    except ErrorValidacion as error:
        etiqueta = conjunto or tipo
        incidencia = Incidencia("$", error.codigo, "error", _LECTURA[error.codigo], etiqueta)
        return Diagnostico(etiqueta, tipo, "no_legible", 0, (incidencia,), {})
    return diagnosticar_documento(contenido, tipo, conjunto=conjunto, documentos_entrada=documentos_entrada)
