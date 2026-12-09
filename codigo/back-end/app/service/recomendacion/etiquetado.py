"""Intercambio CSV de pares y juicios humanos para la evaluación de CVertex."""

import csv
import json
from pathlib import Path
from random import Random

from app.domain.recomendacion_dto import EtiquetaRelevanciaDTO, LoteDTO

from .contratos import ErrorValidacion, Registro, validar_etiquetas
from .evaluacion import Candidatas, clave_perfil, clave_vacante, lote
from .referencias import validar_referencias_etiquetas

_REFERENCIAS = ("perfil_id", "version_perfil", "vacante_id", "version_vacante")
_JUICIO = ("evaluador_id", "relevancia", "justificacion")
_EVIDENCIA_PERFIL = (
    "texto_perfil", "habilidades", "experiencia_meses", "ubicaciones_preferidas", "modalidades_preferidas",
)
_EVIDENCIA_VACANTE = (
    "cargo", "texto_vacante", "habilidades_requeridas", "experiencia_minima_meses", "ubicacion", "modalidad",
)


def _evidencia(registro: Registro, campos: tuple[str, ...]) -> Registro:
    evidencia = {}
    for campo in campos:
        valor = registro[campo]
        if valor is None:
            valor = "no declarado"
        elif isinstance(valor, list):
            valor = ", ".join(valor)
        evidencia[campo] = valor
    return evidencia


def exportar_plantilla_etiquetado(
    ruta: str | Path,
    perfiles: list[Registro],
    vacantes: list[Registro],
    candidatas: Candidatas,
    *,
    semilla: int = 2026,
) -> None:
    """Escribe un par por fila, con evidencia y sin juicios ni datos del ranking."""
    por_perfil = {clave_perfil(perfil): perfil for perfil in perfiles}
    por_vacante = {clave_vacante(vacante): vacante for vacante in vacantes}
    pares = sorted((perfil, vacante) for perfil, referencias in candidatas.items() for vacante in referencias)
    Random(semilla).shuffle(pares)
    with Path(ruta).open("w", encoding="utf-8-sig", newline="") as archivo:
        columnas = (*_REFERENCIAS, *_EVIDENCIA_PERFIL, *_EVIDENCIA_VACANTE, *_JUICIO)
        escritor = csv.DictWriter(archivo, columnas, lineterminator="\n")
        escritor.writeheader()
        for perfil, vacante in pares:
            escritor.writerow({
                **dict(zip(_REFERENCIAS, (*perfil, *vacante), strict=True)),
                **_evidencia(por_perfil[perfil], _EVIDENCIA_PERFIL),
                **_evidencia(por_vacante[vacante], _EVIDENCIA_VACANTE),
                **dict.fromkeys(_JUICIO, ""),
            })


def _leer_juicios_csv(ruta: Path) -> list[Registro]:
    registros = []
    try:
        with ruta.open(encoding="utf-8-sig", newline="") as archivo:
            lector = csv.DictReader(archivo, strict=True)
            encabezado = lector.fieldnames or []
            obligatorias = set((*_REFERENCIAS, *_JUICIO))
            if len(encabezado) != len(set(encabezado)) or not obligatorias.issubset(encabezado):
                raise ErrorValidacion("columnas_invalidas", str(ruta), "Se requieren las columnas del juicio sin duplicados.")
            for fila in lector:
                ubicacion = f"{ruta}:{lector.line_num}"
                if None in fila or any(valor is None for valor in fila.values()):
                    raise ErrorValidacion("fila_invalida", ubicacion, "El número de celdas debe coincidir con el encabezado.")
                registro = {campo: fila[campo].strip() for campo in (*_REFERENCIAS, *_JUICIO)}
                if not any(registro[campo] for campo in _JUICIO):
                    continue
                if not all(registro[campo] for campo in (*_REFERENCIAS, *_JUICIO)):
                    raise ErrorValidacion("juicio_incompleto", ubicacion, "Completa las referencias y los tres campos del juicio.")
                for campo in ("version_perfil", "version_vacante", "relevancia"):
                    try:
                        registro[campo] = int(registro[campo])
                    except ValueError as error:
                        raise ErrorValidacion("entero_invalido", ubicacion, f"{campo} debe ser entero.") from error
                registros.append(registro)
    except (csv.Error, OSError, UnicodeError) as error:
        raise ErrorValidacion("csv_invalido", str(ruta), str(error)) from error
    return registros


def importar_juicios_csv(
    rutas: list[str | Path],
    destino: str | Path,
    perfiles: list[Registro],
    vacantes: list[Registro],
    *,
    consenso: bool = False,
) -> list[Registro]:
    """Convierte filas completadas al contrato JSON tras validar todas las copias."""
    registros = [registro for ruta in rutas for registro in _leer_juicios_csv(Path(ruta))]
    if not registros:
        raise ErrorValidacion("juicios_ausentes", str(destino), "Se requiere al menos un juicio humano completo.")
    documento = lote(registros)
    validar_etiquetas(documento, consenso=consenso)
    validar_referencias_etiquetas(perfiles, vacantes, registros)
    with Path(destino).open("x", encoding="utf-8", newline="\n") as archivo:
        datos = LoteDTO[EtiquetaRelevanciaDTO].model_validate(documento)
        json.dump(datos.model_dump(mode="json"), archivo, ensure_ascii=False, indent=2)
        archivo.write("\n")
    return registros
