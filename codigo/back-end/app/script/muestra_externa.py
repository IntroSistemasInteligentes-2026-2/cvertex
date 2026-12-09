"""Prepara una lista de revisión y propuestas parciales para los lotes históricos."""

import argparse
import json
import re
from collections import Counter, defaultdict, deque
from hashlib import sha256
from pathlib import Path
from random import Random
from unicodedata import normalize

from app.domain.contratos_lote import MODALIDADES, VERSION_ESQUEMA, Registro, leer_json
from app.exceptions.recomendacion import ErrorValidacion
from app.domain.diagnostico_dto import Incidencia, TipoEntrada
from app.service.recomendacion.entradas_externas_lote import diagnosticar_documento
from app.service.recomendacion.evaluacion_lote import lote

SEMILLA = 2026
AREAS = ("BUSINESS-DEVELOPMENT", "FINANCE", "HR", "INFORMATION-TECHNOLOGY", "SALES")
CAMPOS = {
    "perfiles": ("perfil_id", "version_perfil", "categoria_perfil", "cargo_objetivo", "texto_perfil", "habilidades"),
    "vacantes": ("vacante_id", "version_vacante", "categoria_vacante", "cargo", "texto_vacante", "habilidades_requeridas"),
}
CONTACTO = re.compile(
    r"\b[\w.+-]+@[\w.-]+\.[\w]{2,}\b|\blinkedin\.com/in/|"
    r"(?<!\w)(?:\+\d{1,3}[ .-]?)?(?:\(\d{3}\)|\d{3})[ .-]\d{3}[ .-]\d{4}\b",
    re.IGNORECASE,
)
LENGUAJE_AVISO = re.compile(
    r"\b(?:apply now|send your (?:resume|cv)|ideal candidate|we are hiring|"
    r"post[uú]late|env[ií]a tu hoja de vida)\b", re.IGNORECASE,
)


def _clave_texto(texto: str) -> str:
    return " ".join(normalize("NFC", texto).split()).casefold()


def _cribar(
    registro: dict, tipo: TipoEntrada, fuente: str, incidencias: list[Incidencia],
) -> tuple[str | None, set[str]]:
    campo_id, campo_version, campo_area, campo_cargo, campo_texto, campo_habilidades = CAMPOS[tipo]
    id_original = registro.get(campo_id)
    version = registro.get(campo_version)
    fila_origen = registro.get("fila_origen")
    patron_id = r"cand_[0-9]+" if tipo == "perfiles" else r"[0-9]+"
    if (not isinstance(id_original, str) or not re.fullmatch(patron_id, id_original)
            or type(version) is not int or version < 1 or registro.get("fuente_dataset") != fuente
            or (tipo == "perfiles" and (type(fila_origen) is not int or fila_origen < 0))):
        return "referencia_local_incompleta", set()
    if registro.get(campo_area) not in AREAS:
        return "area_no_comparable", set()
    cargo = registro.get(campo_cargo)
    texto = registro.get(campo_texto)
    if not isinstance(cargo, str) or not cargo.strip() or not isinstance(texto, str) or len(texto.split()) < 20:
        return "texto_insuficiente", set()
    habilidades = registro.get(campo_habilidades)
    if not isinstance(habilidades, list) or any(not isinstance(h, str) for h in habilidades):
        return "habilidades_insuficientes", set()
    normalizadas = {_clave_texto(h) for h in habilidades if any(c.isalnum() for c in h)}
    if len(normalizadas) < 2:
        return "habilidades_insuficientes", set()
    codigos = {i.codigo for i in incidencias}
    if CONTACTO.search("\n".join((cargo, texto, *habilidades))):
        return "posible_identificador_personal", set()
    if tipo == "perfiles" and ("posible_requisito_vacante" in codigos or LENGUAJE_AVISO.search(texto)):
        return "posible_contaminacion_perfil", set()
    if "habilidad_posible_frase" in codigos:
        return "habilidad_ambigua", set()
    return None, normalizadas


def _propuesta(registro: dict, tipo: TipoEntrada, fuente: str, indice: int,
               incidencias: list[Incidencia], habilidades: set[str]) -> Registro:
    campo_id, campo_version, campo_area, _, _, _ = CAMPOS[tipo]
    original = registro[campo_id]
    clave = json.dumps([fuente, tipo, original], ensure_ascii=False, separators=(",", ":"))
    identificador = f"externo_{campo_id.removesuffix('_id')}_{sha256(clave.encode('utf-8')).hexdigest()}"
    campos = {campo_id: identificador, campo_version: registro[campo_version]}
    pendientes = {"tipo_dato": "clasificacion_y_permiso_sin_confirmar"}
    if tipo == "perfiles":
        campos["experiencia_meses"] = None
        for preferencia in ("ubicaciones_preferidas", "modalidades_preferidas"):
            if registro.get(preferencia) in (None, []):
                campos[preferencia] = []
            else:
                pendientes[preferencia] = "confirmar_declaracion"
        pendientes.update(documento_id="referencia_de_origen_sin_confirmar", texto_perfil="texto_atribuible_y_sin_identificadores",
                          habilidades="confirmar_atribucion", experiencia_meses="confirmar_periodos_y_solapamientos")
        descartados = ["cargo_objetivo", "texto_perfil", "educacion_texto", "experiencia_texto", "habilidades", "experiencia_meses"]
    else:
        campos.update(experiencia_minima_meses=None, fuente_url=None, fecha_consulta=None)
        if registro.get("ubicacion") is None:
            campos["ubicacion"] = None
        else:
            pendientes["ubicacion"] = "confirmar_valor"
        if registro.get("modalidad") in MODALIDADES:
            campos["modalidad"] = registro["modalidad"]
        else:
            pendientes["modalidad"] = "confirmar_valor"
        pendientes.update(cargo="confirmar_titulo_publicable", texto_vacante="confirmar_descripcion_publicable",
                          habilidades_requeridas="separar_obligatorias_de_deseables",
                          experiencia_minima_meses="confirmar_minimo_obligatorio", fecha_consulta="evidencia_de_consulta",
                          fuente_url="enlace_al_anuncio_si_es_real")
        descartados = ["cargo", "texto_vacante", "texto_procesado", "requisitos_educacion", "habilidades_requeridas",
                       "experiencia_minima_meses"]
    return {
        "origen": {"indice_en_json": indice, "id_original": original, "version_original": registro[campo_version],
                   "fila_origen": registro.get("fila_origen")},
        "area_de_muestreo": registro[campo_area], "propuesta_parcial": campos,
        "regla": "historico_revision_v1", "aprobado_por_persona": False,
        "campos_derivados": [campo_id], "habilidades_distintas_en_fuente": len(habilidades),
        "campos_fuente_descartados": descartados, "pendientes": pendientes,
        "incidencias_fuente": [{"campo": i.campo, "codigo": i.codigo, "severidad": i.severidad} for i in incidencias],
    }


def _seleccionar(datos: object, tipo: TipoEntrada, objetivo: int, semilla: int) -> tuple[list[Registro], Registro]:
    if (not isinstance(datos, dict) or datos.get("version_esquema") != VERSION_ESQUEMA
            or not isinstance(datos.get("registros"), list)):
        raise ValueError(f"Se requiere un contenedor histórico {VERSION_ESQUEMA} para {tipo}.")
    fuente = datos.get("fuente_dataset")
    if not isinstance(fuente, str) or not fuente.strip():
        raise ValueError(f"Falta la fuente declarada para {tipo}.")
    diagnostico = diagnosticar_documento(datos, tipo)
    por_indice = defaultdict(list)
    for incidencia in diagnostico.incidencias:
        por_indice[incidencia.indice].append(incidencia)
    campo_id, _, campo_area, _, campo_texto, _ = CAMPOS[tipo]
    grupos = {area: [] for area in AREAS}
    exclusiones = Counter()
    ids_vistos = set()
    textos_vistos = set()
    for indice, registro in enumerate(datos["registros"]):
        if not isinstance(registro, dict):
            exclusiones["registro_no_objeto"] += 1
            continue
        causa, habilidades = _cribar(registro, tipo, fuente, por_indice[indice])
        if causa:
            exclusiones[causa] += 1
            continue
        texto = _clave_texto(registro[campo_texto])
        if registro[campo_id] in ids_vistos or texto in textos_vistos:
            exclusiones["duplicado_exacto_o_id"] += 1
            continue
        ids_vistos.add(registro[campo_id])
        textos_vistos.add(texto)
        grupos[registro[campo_area]].append((indice, registro, habilidades))

    disponibles = {area: len(grupo) for area, grupo in grupos.items()}
    aleatorio = Random(semilla)
    colas = {}
    for area, grupo in grupos.items():
        grupo.sort(key=lambda entrada: entrada[1][campo_id])
        aleatorio.shuffle(grupo)
        colas[area] = deque(grupo)
    seleccion = []
    firmas = []
    while len(seleccion) < objetivo and any(colas.values()):
        for cola in colas.values():
            while cola and len(seleccion) < objetivo:
                indice, registro, habilidades = cola.popleft()
                tokens = re.findall(r"\w+", _clave_texto(registro[campo_texto]))
                firma = set(zip(tokens, tokens[1:], tokens[2:]))
                if firma and any(5 * len(firma & anterior) >= 4 * len(firma | anterior) for anterior in firmas):
                    exclusiones["casi_duplicado"] += 1
                    continue
                firmas.append(firma)
                seleccion.append(_propuesta(registro, tipo, fuente, indice, por_indice[indice], habilidades))
                break
    diagnostico_parcial = diagnosticar_documento(lote([fila["propuesta_parcial"] for fila in seleccion]), tipo)
    elegidas = Counter(fila["area_de_muestreo"] for fila in seleccion)
    informe = {
        "examinados": diagnostico.cantidad_registros, "objetivo": objetivo, "diagnostico_fuente": diagnostico.resumen(),
        "exclusiones": dict(exclusiones), "fuera_del_cupo": sum(map(len, colas.values())), "tras_filtros_por_area": disponibles,
        "seleccionados_para_revision": len(seleccion), "seleccionados_por_area": {area: elegidas[area] for area in AREAS},
        "aprobados_por_persona": 0, "aptos_para_recomendacion": 0,
        "diagnostico_propuestas_parciales": diagnostico_parcial.resumen(),
    }
    return seleccion, informe


def preparar_revision(perfiles: Path, vacantes: Path, salida: Path, *, semilla: int = SEMILLA) -> Registro:
    """Emite únicamente artefactos para revisión interna y conserva las fuentes."""
    if salida.exists():
        raise FileExistsError("El destino ya existe. Seleccione un directorio nuevo.")
    reporte = {"uso": "revision_interna", "estado": "bloqueado_para_recomendacion", "semilla": semilla, "lotes": {}}
    manifiesto = {"uso": "revision_interna", "estado": reporte["estado"], "semilla": semilla, "lotes": {}}
    for tipo, ruta, objetivo in (("perfiles", perfiles, 10), ("vacantes", vacantes, 40)):
        huella = sha256(ruta.read_bytes()).hexdigest()
        datos = leer_json(ruta)
        seleccion, informe = _seleccionar(datos, tipo, objetivo, semilla)
        if sha256(ruta.read_bytes()).hexdigest() != huella:
            raise ValueError(f"La fuente de {tipo} cambió durante la selección.")
        reporte["lotes"][tipo] = informe
        manifiesto["lotes"][tipo] = {"archivo_fuente": ruta.as_posix(), "sha256_fuente": huella,
                                     "fuente_dataset_declarada": datos["fuente_dataset"], "candidatos": seleccion}
    salida.mkdir(parents=True)
    for nombre, contenido in (("manifiesto_revision.json", manifiesto), ("informe_agregado.json", reporte)):
        (salida / nombre).write_text(json.dumps(contenido, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                                   encoding="utf-8", newline="\n")
    return reporte


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--perfiles", default=Path("documentacion/Perfiles/perfiles.json"), type=Path)
    parser.add_argument("--vacantes", default=Path("documentacion/vacantes/vacantes.json"), type=Path)
    parser.add_argument("--salida", required=True, type=Path)
    args = parser.parse_args()
    if Path(".cache").resolve() not in args.salida.resolve().parents:
        parser.error("La salida de revisión debe estar dentro de .cache/.")
    try:
        reporte = preparar_revision(args.perfiles, args.vacantes, args.salida)
    except ErrorValidacion as error:
        parser.exit(1, f"No se pudo leer el JSON de entrada ({error.codigo}).\n")
    except FileExistsError as error:
        parser.exit(1, f"No se pudo preparar la revisión: {error}\n")
    except OSError:
        parser.exit(1, "No se pudo leer una fuente o guardar el paquete de revisión.\n")
    except ValueError as error:
        parser.exit(1, f"No se pudo preparar la revisión: {error}\n")
    print(json.dumps(reporte, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
