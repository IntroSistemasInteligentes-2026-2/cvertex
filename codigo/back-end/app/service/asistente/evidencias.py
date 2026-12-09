"""Recuperación determinista; ninguna evidencia procede del cliente ni del LLM."""

import hashlib
import json
import re
from dataclasses import dataclass
from unicodedata import normalize

from app.domain.asistente_dto import EvidenciaAsistenteDTO
from app.domain.recomendacion_dto import ComprobacionRequisitoDTO, PerfilRecomendadorDTO, RecomendacionesDTO, VacanteDTO, VacanteRecomendadaDTO


@dataclass(frozen=True)
class ContextoEvidencias:
    evidencias: tuple[EvidenciaAsistenteDTO, ...]
    informacion_faltante: tuple[str, ...]
    comprobaciones: tuple[ComprobacionRequisitoDTO, ...] = ()


def _normalizar(texto: str) -> str:
    return normalize("NFKD", texto.casefold()).encode("ascii", "ignore").decode("ascii")


def _temas(pregunta: str) -> set[str]:
    texto = _normalizar(pregunta)
    patrones = {
        "habilidades": r"habilidad|competencia|conocimient|tecnolog|herramienta|destreza",
        "experiencia": r"experiencia|trayectoria|antiguedad|meses|anos|laboral",
        "educacion": r"educacion|formacion|estudio|titulo|grado|certificaci|academi",
        "ubicacion": r"ubicacion|ciudad|lugar|donde|sede|geograf|region",
        "modalidad": r"modalidad|remoto|presencial|hibrid|teletrabajo",
        "similitud": r"similitud|puntaje|puntuacion|score|ranking|posicion|tf.idf",
        "salario": r"salario|sueldo|remuneracion|pago",
        "empresa": r"empresa|empleador|organizacion|compania",
    }
    return {tema for tema, patron in patrones.items() if re.search(patron, texto)}


def _fragmento(texto: str, limite: int = 700) -> str:
    return re.sub(r"\s+", " ", texto).strip()[:limite].rstrip()


def _evidencia(origen: str, campo: str, entidad_id: str, version: str | int | None, valor: str) -> EvidenciaAsistenteDTO:
    referencia = json.dumps([origen, campo, entidad_id, version, valor], ensure_ascii=False, separators=(",", ":"))
    identificador = "evidencia_" + hashlib.sha256(referencia.encode("utf-8")).hexdigest()[:20]
    return EvidenciaAsistenteDTO(
        evidencia_id=identificador, origen=origen, campo=campo,
        entidad_id=entidad_id, version=version, valor=valor,
    )


def recuperar_evidencias(
    perfil: PerfilRecomendadorDTO,
    perfil_original: object,
    vacante: VacanteDTO,
    ranking: RecomendacionesDTO,
    resultado: VacanteRecomendadaDTO,
    pregunta: str,
) -> ContextoEvidencias:
    """Comprueba la cadena perfil → ranking → resultado → vacante y recupera sus campos."""
    if (ranking.perfil_id, ranking.version_perfil) != (perfil.perfil_id, perfil.version_perfil):
        raise ValueError("El ranking no pertenece al perfil seleccionado.")
    clave = (vacante.vacante_id, vacante.version_vacante)
    if clave != (resultado.vacante_id, resultado.version_vacante):
        raise ValueError("La vacante no corresponde al resultado seleccionado.")
    if sum((r.vacante_id, r.version_vacante) == clave for r in ranking.resultados) != 1:
        raise ValueError("El resultado no es único en la recomendación.")
    if resultado.model_dump() != next(r for r in ranking.resultados if (r.vacante_id, r.version_vacante) == clave).model_dump():
        raise ValueError("El resultado difiere del ranking validado.")

    evidencias: list[EvidenciaAsistenteDTO] = []

    def agregar(origen: str, campo: str, entidad: str, version: str | int | None, valor: object) -> None:
        if valor is not None and str(valor).strip():
            evidencias.append(_evidencia(origen, campo, entidad, version, str(valor)))

    for indice, habilidad in enumerate(perfil.habilidades):
        agregar("perfil", f"habilidades[{indice}]", perfil.perfil_id, perfil.version_perfil, habilidad)
    agregar("perfil", "experiencia_meses", perfil.perfil_id, perfil.version_perfil, perfil.experiencia_meses)
    experiencia_texto = getattr(perfil_original, "experiencia_texto", None)
    if experiencia_texto and experiencia_texto.strip():
        agregar("perfil", "experiencia_texto", perfil.perfil_id, perfil.version_perfil, _fragmento(experiencia_texto))
    agregar("perfil", "cargo_objetivo", perfil.perfil_id, perfil.version_perfil, getattr(perfil_original, "cargo_objetivo", None))
    agregar("perfil", "educacion_texto", perfil.perfil_id, perfil.version_perfil,
            _fragmento(getattr(perfil_original, "educacion_texto", "") or ""))
    for indice, ubicacion in enumerate(perfil.ubicaciones_preferidas):
        agregar("perfil", f"ubicaciones_preferidas[{indice}]", perfil.perfil_id, perfil.version_perfil, ubicacion)
    for indice, modalidad in enumerate(perfil.modalidades_preferidas):
        agregar("perfil", f"modalidades_preferidas[{indice}]", perfil.perfil_id, perfil.version_perfil, modalidad.value)

    agregar("vacante", "cargo", vacante.vacante_id, vacante.version_vacante, vacante.cargo)
    agregar("vacante", "texto_vacante", vacante.vacante_id, vacante.version_vacante, _fragmento(vacante.texto_vacante))
    for indice, habilidad in enumerate(vacante.habilidades_requeridas):
        agregar("vacante", f"habilidades_requeridas[{indice}]", vacante.vacante_id, vacante.version_vacante, habilidad)
    agregar("vacante", "experiencia_minima_meses", vacante.vacante_id, vacante.version_vacante, vacante.experiencia_minima_meses)
    agregar("vacante", "ubicacion", vacante.vacante_id, vacante.version_vacante, vacante.ubicacion)
    agregar("vacante", "modalidad", vacante.vacante_id, vacante.version_vacante, vacante.modalidad.value)

    agregar("recomendacion", "metodo", ranking.ejecucion_id, ranking.version_modelo, ranking.metodo.value)
    agregar("recomendacion", "puntaje_similitud", ranking.ejecucion_id, ranking.version_modelo, resultado.puntaje_similitud)
    agregar("recomendacion", "posicion", ranking.ejecucion_id, ranking.version_modelo, resultado.posicion)
    for indice, comprobacion in enumerate(resultado.comprobaciones_requisitos):
        valor = json.dumps(comprobacion.model_dump(mode="json"), ensure_ascii=False, separators=(",", ":"))
        agregar("recomendacion", f"comprobaciones_requisitos[{indice}]", ranking.ejecucion_id, ranking.version_politica, valor)
    fuentes_resumen = [e for e in evidencias if e.origen == "recomendacion"
                       and e.campo in ("metodo", "puntaje_similitud", "posicion")]

    # Los avisos dependen de los campos disponibles y del tema de la consulta.
    normalizada = _normalizar(pregunta)
    temas = _temas(pregunta)
    faltante = []
    if "experiencia" in temas and perfil.experiencia_meses is None and not experiencia_texto:
        faltante.append("El perfil no documenta experiencia ni meses de experiencia.")
    if "habilidades" in temas and not perfil.habilidades:
        faltante.append("El perfil no declara habilidades.")
    if "educacion" in temas and not (getattr(perfil_original, "educacion_texto", None) or "").strip():
        faltante.append("El perfil no documenta educación o formación.")
    if "educacion" in temas and not re.search(r"educacion|formacion|estudio|titulo|grado|certificaci|academi", _normalizar(vacante.texto_vacante)):
        faltante.append("La vacante no declara información sobre educación o formación.")
    if "ubicacion" in temas and not vacante.ubicacion:
        faltante.append("La vacante no especifica ubicación.")
    if "modalidad" in temas and vacante.modalidad.value == "no_especificado":
        faltante.append("La vacante no especifica modalidad.")
    if "salario" in temas and not re.search(r"salario|sueldo|remuneracion|\bpago\b", _normalizar(vacante.texto_vacante)):
        faltante.append("El catálogo no contiene información salarial.")
    if "empresa" in temas and not re.search(r"empresa|empleador|organizacion|compania", _normalizar(vacante.texto_vacante)):
        faltante.append("El catálogo no identifica la empresa empleadora.")
    if "ubicacion" in temas and re.search(r"prefer|coincid|compatib|mi ubicacion|mi ciudad", normalizada) and not perfil.ubicaciones_preferidas:
        faltante.append("El perfil no declara ubicaciones preferidas.")
    if "modalidad" in temas and re.search(r"prefer|coincid|compatib|mi modalidad", normalizada) and not perfil.modalidades_preferidas:
        faltante.append("El perfil no declara modalidades preferidas.")

    # Las consultas combinadas conservan la unión de fuentes de cada tema.
    if temas and not re.search(r"recomiend|recomend|compatib|mejor", normalizada):
        campos = {
            "habilidades": ("habilidades[", "habilidades_requeridas[", "comprobaciones_requisitos[", "cargo"),
            "experiencia": ("experiencia_meses", "experiencia_texto", "experiencia_minima_meses", "comprobaciones_requisitos[", "cargo"),
            "educacion": ("educacion_texto", "texto_vacante", "cargo"),
            "ubicacion": ("ubicaciones_preferidas[", "ubicacion", "cargo"),
            "modalidad": ("modalidades_preferidas[", "modalidad", "cargo"),
            "similitud": ("cargo_objetivo", "cargo", "texto_vacante", "puntaje_similitud", "posicion"),
            "salario": ("texto_vacante", "cargo"),
            "empresa": ("texto_vacante", "cargo"),
        }
        permitidos = {campo for tema in temas for campo in campos[tema]}
        evidencias = [e for e in evidencias if any(e.campo.startswith(campo) for campo in permitidos)]
        if "habilidades" not in temas:
            evidencias = [e for e in evidencias if not (e.origen == "recomendacion" and e.campo.startswith("comprobaciones_requisitos[")
                          and '"requisito":"habilidad"' in e.valor)]
        if "experiencia" not in temas:
            evidencias = [e for e in evidencias if not (e.origen == "recomendacion" and e.campo.startswith("comprobaciones_requisitos[")
                          and '"requisito":"experiencia_minima_meses"' in e.valor)]

    # resumen_ranking siempre entrega estos tres hechos al LLM: deben poder citarse.
    for fuente in fuentes_resumen:
        if fuente not in evidencias:
            evidencias.append(fuente)

    return ContextoEvidencias(tuple(evidencias), tuple(faltante), tuple(resultado.comprobaciones_requisitos))
