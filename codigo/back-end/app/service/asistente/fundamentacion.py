"""Verificaciones acotadas de afirmaciones basadas en requisitos estructurados."""

import json
import re
from unicodedata import normalize

from app.domain.asistente_dto import EvidenciaAsistenteDTO

from .evidencias import ContextoEvidencias


def _normalizar(texto: str) -> str:
    return normalize("NFKD", texto.casefold()).encode("ascii", "ignore").decode("ascii")


def _menciona(texto: str, valor: str) -> bool:
    return bool(re.search(r"(?<!\w)" + re.escape(_normalizar(valor)) + r"(?!\w)", texto))


def _estado(frase: str) -> str | None:
    if re.search(r"no (?:se )?cumpl|incumpl|no esta cumplid|no queda cumplid|por debajo del minimo", frase):
        return "no_cumple"
    if re.search(r"sin evidencia|no (?:se )?puede (?:verific|determin|afirm|asegur|comprob)|no (?:se )?(?:demuestra|acredita|documenta)|no consta|falta (?:evidencia|informacion)|no hay (?:evidencia|datos)|no tiene evidencia suficiente", frase):
        return "sin_evidencia"
    if re.search(r"\b(?:cumple|cumplen|cumplid[oa]s?|coincid\w*|satisf\w*|cubren|cubre|alinead[oa]s?)\b|se ajusta", frase):
        return "cumple"
    return None


def _clausulas(respuesta: str, habilidades: set[str]) -> list[str]:
    """Separa afirmaciones autónomas; conserva sujetos coordinados como «Python y SQL»."""
    iniciales = re.split(r"(?<=[.!?])\s+|\s*;\s*|,\s*(?:pero|sin embargo)\s+|\s+pero\s+", respuesta)
    nombres = "|".join(re.escape(nombre) for nombre in sorted(habilidades, key=len, reverse=True))
    if not nombres:
        return [parte for parte in iniciales if parte.strip()]
    inicio_habilidad = re.compile(rf"^(?:{nombres})(?!\w)")
    clausulas = []
    for parte in iniciales:
        restante = parte.strip()
        while restante:
            corte = None
            for conector in re.finditer(r",\s*(?:y\s+)?|\s+y\s+", restante):
                izquierda = restante[:conector.start()].strip()
                derecha = restante[conector.end():].strip()
                derecha_normalizada = _normalizar(derecha)
                afirmacion_derecha = (_estado(derecha_normalizada)
                                     or re.search(r"\b(?:es|figura|requiere|solicita|declara|posee|tiene)\b", derecha_normalizada))
                if (_estado(_normalizar(izquierda))
                        and inicio_habilidad.match(derecha_normalizada)
                        and afirmacion_derecha):
                    corte = (izquierda, derecha)
                    break
            if corte is None:
                clausulas.append(restante)
                break
            clausulas.append(corte[0])
            restante = corte[1]
    return clausulas


def _fuente(evidencias: dict[str, EvidenciaAsistenteDTO], ids: set[str], origen: str, campo: str, valor: str | None = None) -> bool:
    return any(e.origen == origen and e.campo.startswith(campo)
               and (valor is None or _normalizar(e.valor) == _normalizar(valor))
               for i, e in evidencias.items() if i in ids)


def _comprobaciones(contexto: ContextoEvidencias) -> dict[tuple[str, str], tuple[str, str]]:
    salida = {}
    for e in contexto.evidencias:
        if e.origen == "recomendacion" and e.campo.startswith("comprobaciones_requisitos["):
            dato = json.loads(e.valor)
            salida[(dato["requisito"], _normalizar(str(dato["valor_requerido"])))] = (dato["estado"], e.evidencia_id)
    return salida


def validar_afirmaciones(respuesta: str, evidencia_ids: list[str], contexto: ContextoEvidencias) -> None:
    """Rechaza contradicciones y citas irrelevantes para hechos comprobables.

    No interpreta todo el lenguaje natural. Solo cubre habilidades estructuradas,
    experiencia mínima y los tres estados de la política de requisitos.
    """
    evidencias = {e.evidencia_id: e for e in contexto.evidencias}
    ids = set(evidencia_ids)
    comprobaciones = _comprobaciones(contexto)
    habilidades = {
        clave[1]: (estado, identificador)
        for clave, (estado, identificador) in comprobaciones.items() if clave[0] == "habilidad"
    }
    habilidades_conocidas = {_normalizar(str(c.valor_requerido)) for c in contexto.comprobaciones
                            if c.requisito == "habilidad"}
    experiencia = next(((estado, identificador) for (requisito, _), (estado, identificador)
                        in comprobaciones.items() if requisito == "experiencia_minima_meses"), None)

    for original in _clausulas(respuesta, habilidades_conocidas):
        frase = _normalizar(original)
        estado_dicho = _estado(frase)
        habilidades_dichas = [h for h in habilidades_conocidas if _menciona(frase, h)]
        tema_experiencia = bool(re.search(r"experiencia|meses|antiguedad|trayectoria", frase))
        tema_requisito = bool(re.search(r"requisit|habilidad|competencia", frase))

        for habilidad in habilidades_dichas:
            atribuye_perfil = bool(re.search(r"(?:perfil|candidato).{0,55}(?:tiene|posee|declara|incluye|indica|menciona|conoce|domina|maneja).{0,60}" + re.escape(habilidad), frase))
            if atribuye_perfil:
                if not _fuente(evidencias, ids, "perfil", "habilidades[", habilidad):
                    raise ValueError(f"La habilidad {habilidad} atribuida al perfil carece de su fuente.")
            menciona_exigencia = bool(re.search(r"(?:requiere|requerid|solicit|exige|exigida|pide)", frase)
                                    and re.search(r"vacante|oferta|habilidades? requeridas?", frase))
            if menciona_exigencia and estado_dicho is None:
                if not _fuente(evidencias, ids, "vacante", "habilidades_requeridas[", habilidad):
                    raise ValueError(f"La habilidad {habilidad} requerida no cita el campo de la vacante.")
            if estado_dicho:
                if habilidad not in habilidades:
                    raise ValueError(f"La comprobación de {habilidad} no está en el contexto recuperado.")
                estado_real, id_comprobacion = habilidades[habilidad]
                if estado_dicho != estado_real:
                    raise ValueError(f"La conclusión sobre {habilidad} contradice su comprobación {estado_real}.")
                if estado_dicho == "no_cumple":
                    raise ValueError("La política de habilidades no demuestra ausencia; usa sin_evidencia.")
                par = (_fuente(evidencias, ids, "perfil", "habilidades[", habilidad)
                       and _fuente(evidencias, ids, "vacante", "habilidades_requeridas[", habilidad))
                if id_comprobacion not in ids and not (estado_dicho == "cumple" and par):
                    raise ValueError(f"La afirmación sobre {habilidad} no cita su comprobación ni sus dos fuentes.")

        if estado_dicho and tema_experiencia:
            if experiencia is None:
                raise ValueError("No existe un requisito estructurado de experiencia para esa conclusión.")
            estado_real, id_comprobacion = experiencia
            if estado_dicho != estado_real:
                raise ValueError(f"La conclusión sobre experiencia contradice su comprobación {estado_real}.")
            par = (_fuente(evidencias, ids, "perfil", "experiencia_meses")
                   and _fuente(evidencias, ids, "vacante", "experiencia_minima_meses"))
            if id_comprobacion not in ids and not (estado_dicho == "cumple" and par):
                raise ValueError("La conclusión sobre experiencia no cita su comprobación ni sus dos fuentes.")

        afirmacion_global = bool(re.search(r"todos? los requisitos|totalidad de (?:los )?requisitos", frase))
        if estado_dicho and tema_requisito and (not habilidades_dichas or afirmacion_global):
            if (re.search(r"\brequisito\b", frase) and not re.search(r"\brequisitos\b", frase)
                    and not tema_experiencia and not re.search(r"habilidad|competencia", frase)):
                raise ValueError("La conclusión no identifica el requisito singular al que se refiere.")
            if afirmacion_global:
                seleccionadas = list(contexto.comprobaciones)
            elif re.search(r"habilidad|competencia", frase):
                seleccionadas = [c for c in contexto.comprobaciones if c.requisito == "habilidad"]
            elif tema_experiencia:
                seleccionadas = [c for c in contexto.comprobaciones if c.requisito == "experiencia_minima_meses"]
            else:
                seleccionadas = list(contexto.comprobaciones)
            if not seleccionadas or not all(c.estado.value == estado_dicho for c in seleccionadas):
                raise ValueError("La conclusión global sobre requisitos no coincide con todos los requisitos.")
            for comprobacion in seleccionadas:
                clave = (comprobacion.requisito, _normalizar(str(comprobacion.valor_requerido)))
                dato = comprobaciones.get(clave)
                if dato is None:
                    raise ValueError(f"Falta la fuente del requisito {comprobacion.requisito}.")
                _, id_comprobacion = dato
                valor = str(comprobacion.valor_requerido)
                par_habilidad = (comprobacion.requisito == "habilidad"
                                 and _fuente(evidencias, ids, "perfil", "habilidades[", valor)
                                 and _fuente(evidencias, ids, "vacante", "habilidades_requeridas[", valor))
                par_experiencia = (comprobacion.requisito == "experiencia_minima_meses"
                                   and _fuente(evidencias, ids, "perfil", "experiencia_meses")
                                   and _fuente(evidencias, ids, "vacante", "experiencia_minima_meses"))
                if id_comprobacion not in ids and not (estado_dicho == "cumple" and (par_habilidad or par_experiencia)):
                    raise ValueError(f"Faltan fuentes del requisito {comprobacion.requisito}:{valor}.")

        if estado_dicho == "cumple" and re.search(r"requisit.{0,35}(educacion|formacion|ubicacion|modalidad)", frase):
            raise ValueError("El recomendador no calcula cumplimiento de educación, ubicación o modalidad.")

        if estado_dicho and re.search(r"educacion|formacion|titulo|certificaci", frase):
            raise ValueError("No existe una comprobación estructurada de educación para afirmar coincidencia.")
        for tema, campo_perfil, campo_vacante in (
            ("ubicacion", "ubicaciones_preferidas[", "ubicacion"),
            ("modalidad", "modalidades_preferidas[", "modalidad"),
        ):
            # «Compatible con el perfil» también afirma una coincidencia, aunque
            # no use «coincide». El dato de la vacante por sí solo no la prueba.
            tema_mencionado = bool(re.search(
                r"ubicacion|ubicad|ciudad|sede" if tema == "ubicacion"
                else r"modalidad|remot|presencial|hibrid|teletrabajo", frase,
            ))
            compatibilidad_perfil = bool(re.search(r"compatib|coincid|se ajusta|alinead", frase)
                                          and re.search(r"perfil|candidat|disponibilidad|preferencia", frase))
            if tema_mencionado and (estado_dicho == "cumple" or compatibilidad_perfil):
                valores_vacante = [e.valor for e in evidencias.values()
                                   if e.origen == "vacante" and e.campo == campo_vacante]
                if not any(_fuente(evidencias, ids, "perfil", campo_perfil, valor)
                           and _fuente(evidencias, ids, "vacante", campo_vacante, valor)
                           for valor in valores_vacante):
                    raise ValueError(f"La coincidencia de {tema} carece de preferencias y vacante concordantes.")

        for numero in re.findall(r"\b(?:puntaje|similitud|tf.idf)\b.{0,35}?\b(\d+[.,]\d+)\b", frase):
            fuentes = [e for e in evidencias.values() if e.origen == "recomendacion"
                       and e.campo == "puntaje_similitud" and e.evidencia_id in ids]
            if not fuentes or abs(float(numero.replace(",", ".")) - float(fuentes[0].valor)) > 0.0005:
                raise ValueError("El puntaje citado no coincide con la evidencia del ranking.")
        for numero in re.findall(r"\bposicion\s+(\d+)\b", frase):
            if not _fuente(evidencias, ids, "recomendacion", "posicion", numero):
                raise ValueError("La posición citada no coincide con la evidencia del ranking.")

        # Una cantidad de meses que no figura en las fuentes estructuradas no puede
        # justificarse citando otra evidencia verdadera.
        cantidades = {int(m) for m in re.findall(r"\b(\d+)\s+meses?\b", frase)}
        disponibles = {int(e.valor) for e in evidencias.values()
                       if e.campo in ("experiencia_meses", "experiencia_minima_meses")}
        if cantidades - disponibles:
            raise ValueError("La cantidad de meses citada no aparece en el perfil ni la vacante.")
        for cantidad in re.findall(r"\b(?:perfil|candidato)\s+(?:tiene|acredita|declara|posee|registra|cuenta con)\s+(\d+)\s+meses?\b", frase):
            valor = int(cantidad)
            campo = next((e for e in evidencias.values() if e.origen == "perfil"
                          and e.campo == "experiencia_meses" and int(e.valor) == valor), None)
            if campo is None:
                raise ValueError("Los meses atribuidos al perfil contradicen su campo de experiencia.")
            if campo.evidencia_id not in ids and not (experiencia and experiencia[1] in ids):
                raise ValueError("Los meses atribuidos al perfil no tienen una fuente pertinente.")
