"""Convierte un CSV de candidatos o un CV en texto plano al JSON de CVertex."""

import csv
import json
import re
import sys
from contextlib import ExitStack, contextmanager
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4


# Configuración: las rutas relativas parten de la carpeta del script.
RUTA_ENTRADA = Path("cv_1000.csv")  # También admite un solo CV en formato .txt.
RUTA_SALIDA = Path("perfiles_jobicy.json")
LIMITE_PERFILES = None  # Solo para CSV. Usa, por ejemplo, 10 para una prueba.
FUENTE_CSV = "Shresth786/job-resume-matching"
RUTA_MODELO = Path("job-skills-extractor")
RUTA_EVIDENCIA = Path("habilidades_evidencia_jobicy.json")  # Usa None para omitirla.
MODO_HABILIDADES = "balanced"  # También puedes usar "precision".
HILOS_CPU = 14

# Completa estos datos solo si los conoces por fuera del CV.
PERFIL_ID = None  # Por ejemplo: "cand_02367". Si falta, se genera un UUID.
TIPO_DATO = None  # Por ejemplo: "dataset" o "real", según el contrato.
FUENTE_DATASET = None
FILA_ORIGEN = None
CATEGORIA_CONFIRMADA = None

ENCABEZADOS = {
    "cargo_objetivo": ("target position", "cargo objetivo", "puesto objetivo"),
    "habilidades": ("skills", "technical skills", "habilidades", "competencias"),
    "educacion_texto": ("education", "educación", "formación académica"),
    "experiencia_texto": (
        "work experience", "professional experience", "experience",
        "experiencia laboral", "experiencia profesional", "experiencia"
    ),
    "ubicaciones_preferidas": ("preferred locations", "ubicaciones preferidas"),
    "modalidades_preferidas": ("preferred work modes", "modalidades preferidas"),
    "otras": (
        "objective", "objetivo", "summary", "resumen", "certifications",
        "certificaciones", "languages", "idiomas", "projects", "proyectos",
        "references", "referencias"
    ),
}

ALIAS_SECCION = {
    alias.casefold(): campo
    for campo, aliases in ENCABEZADOS.items() for alias in aliases
}

NOMBRES_SECCION = "|".join(
    re.escape(alias) for alias in sorted(ALIAS_SECCION, key=len, reverse=True)
)

PATRON_SECCION = re.compile(
    rf"(?im)(?:^[ \t]*(?P<linea>{NOMBRES_SECCION})[ \t]*(?:[:：][ \t]*|(?=\n|$))"
    rf"|(?<!\S)(?P<en_linea>{NOMBRES_SECCION})[ \t]*[:：][ \t]*)"
)

MESES = {
    alias: numero for numero, aliases in enumerate((
        "jan january ene enero", "feb february febrero", "mar march marzo",
        "apr april abr abril", "may mayo", "jun june junio",
        "jul july julio", "aug august ago agosto", "sep sept september septiembre",
        "oct october octubre", "nov november noviembre", "dec december dic diciembre",
    ), start=1) for alias in aliases.split()
}
NOMBRES_MES = "|".join(sorted(MESES, key=len, reverse=True))
FECHA = rf"(?:{NOMBRES_MES})\.?[ \t]+(?:19|20)\d{{2}}"
PATRON_PERIODO = re.compile(
    rf"(?<!\w)(?P<inicio>{FECHA})[ \t]*(?:to|hasta|a|[-–—])[ \t]*(?P<fin>{FECHA})(?!\d)",
    re.IGNORECASE,
)


def separar_secciones(texto):
    marcas = list(PATRON_SECCION.finditer(texto))
    secciones = {}
    for indice, marca in enumerate(marcas):
        etiqueta = marca.group("linea") or marca.group("en_linea")
        campo = ALIAS_SECCION[etiqueta.casefold()]
        fin = marcas[indice + 1].start() if indice + 1 < len(marcas) else len(texto)
        contenido = texto[marca.end():fin].strip()
        if contenido:
            secciones.setdefault(campo, []).append(contenido)
    return {campo: "\n".join(bloques) for campo, bloques in secciones.items()}


@lru_cache(maxsize=1)
def cargar_extractor(ruta_modelo, hilos):
    """Carga una instancia de Jobicy y la reutiliza durante el proceso."""
    if not (ruta_modelo / "skills_extractor.py").is_file():
        raise FileNotFoundError(
            f"No se encontró Jobicy en {ruta_modelo}. "
            "Descarga el repositorio completo en RUTA_MODELO."
        )

    sys.path.insert(0, str(ruta_modelo))
    try:
        from skills_extractor import SkillExtractor
    except ImportError as error:
        raise RuntimeError(
            f"No se pudo importar Jobicy: {error}. "
            "Instala las dependencias de su requirements.txt."
        ) from error
    finally:
        sys.path.pop(0)

    return SkillExtractor(model_dir=ruta_modelo, threads=hilos)


def extraer_habilidades(texto):
    carpeta = Path(__file__).resolve().parent
    ruta_modelo = (carpeta / RUTA_MODELO).resolve()
    extractor = cargar_extractor(ruta_modelo, HILOS_CPU)
    return extractor.extract(texto, mode=MODO_HABILIDADES, input_format="text")


def detectar_habilidades(texto):
    return extraer_habilidades(texto)["skills"]


def indice_mes(fecha):
    mes, anio = fecha.casefold().split()
    return int(anio) * 12 + MESES[mes.rstrip(".")] - 1


def calcular_meses_de_periodos(experiencia):
    """Cuenta meses transcurridos en rangos cerrados y evita duplicar solapamientos."""
    if not experiencia:
        return None

    meses = set()
    for periodo in PATRON_PERIODO.finditer(experiencia):
        inicio = indice_mes(periodo.group("inicio"))
        fin = indice_mes(periodo.group("fin"))
        if fin > inicio:
            meses.update(range(inicio, fin))
    return len(meses) if meses else None


def leer_lista(texto):
    if not texto:
        return []
    valores = [parte.strip(" \t•-") for parte in re.split(r"[,;\n]", texto)]
    return list(dict.fromkeys(valor for valor in valores if valor))


def construir_perfil(texto, perfil_id=None, tipo_dato=None, fuente_dataset=None,
                     fila_origen=None, categoria_confirmada=None, *, resultado_habilidades=None):
    if not texto.strip():
        raise ValueError("El archivo de entrada está vacío.")

    secciones = separar_secciones(texto.replace("\r\n", "\n").replace("\r", "\n"))
    experiencia = secciones.get("experiencia_texto")
    if resultado_habilidades is None:
        resultado_habilidades = extraer_habilidades(texto)

    return {
        "perfil_id": perfil_id or f"perfil_{uuid4().hex}",
        "habilidades": resultado_habilidades["skills"],
        "educacion_texto": secciones.get("educacion_texto"),
        "experiencia_texto": experiencia,
        "experiencia_meses": calcular_meses_de_periodos(experiencia),
        "cargo_objetivo": secciones.get("cargo_objetivo"),
        "categoria_perfil": categoria_confirmada,
        "ubicaciones_preferidas": leer_lista(secciones.get("ubicaciones_preferidas")),
        "modalidades_preferidas": leer_lista(secciones.get("modalidades_preferidas")),
        "tipo_dato": tipo_dato,
        "fuente_dataset": fuente_dataset,
        "fila_origen": fila_origen,
    }


def escribir_json(ruta, contenido):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(contenido, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")



@contextmanager
def abrir_salida_temporal(ruta):
    """Publica un JSON terminado y conserva la salida anterior ante un fallo."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    temporal = NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=ruta.parent, suffix=".tmp", delete=False
    )
    ruta_temporal = Path(temporal.name)
    try:
        with temporal:
            yield temporal
        ruta_temporal.replace(ruta)
    finally:
        ruta_temporal.unlink(missing_ok=True)


def escribir_elemento(archivo, contenido, cantidad):
    if cantidad:
        archivo.write(",\n")
    json.dump(contenido, archivo, ensure_ascii=False)


def procesar_csv(entrada, salida, evidencia):
    if LIMITE_PERFILES is not None and LIMITE_PERFILES < 1:
        raise ValueError("LIMITE_PERFILES debe ser un entero positivo o None.")
    csv.field_size_limit(10_000_000)
    cantidad = 0
    omitidos = 0

    with entrada.open(encoding="utf-8-sig", newline="") as archivo:
        lector = csv.DictReader(archivo)
        if not {"candidate_id", "resume_text"}.issubset(lector.fieldnames or []):
            raise ValueError("El CSV debe incluir las columnas candidate_id y resume_text.")

        with ExitStack() as salidas:
            perfiles = salidas.enter_context(abrir_salida_temporal(salida))
            evidencias = (
                salidas.enter_context(abrir_salida_temporal(evidencia)) if evidencia else None
            )
            perfiles.write("[\n")
            if evidencias is not None:
                evidencias.write("[\n")

            for numero, fila in enumerate(lector, start=1):
                texto = fila.get("resume_text") or ""
                if not texto.strip():
                    omitidos += 1
                    continue

                candidato = (fila.get("candidate_id") or "").strip()
                if not candidato:
                    raise ValueError(f"Falta candidate_id en el registro CSV {numero}.")

                try:
                    origen = (fila.get("source_row") or "").strip()
                    fila_origen = int(origen) if origen else None
                    resultado = extraer_habilidades(texto)
                    perfil = construir_perfil(
                        texto, perfil_id=candidato, tipo_dato="dataset",
                        fuente_dataset=FUENTE_CSV, fila_origen=fila_origen,
                        categoria_confirmada=(fila.get("inferred_category") or "").strip() or None,
                        resultado_habilidades=resultado,
                    )
                except Exception as error:
                    raise RuntimeError(f"Error en el candidato {candidato}: {error}") from error

                escribir_elemento(perfiles, perfil, cantidad)
                if evidencias is not None:
                    escribir_elemento(
                        evidencias, {"perfil_id": candidato, **resultado}, cantidad
                    )
                cantidad += 1
                if cantidad % 100 == 0:
                    print(f"Perfiles procesados: {cantidad}", flush=True)
                if cantidad == LIMITE_PERFILES:
                    break

            if not cantidad:
                raise ValueError("El CSV no contiene candidatos con texto para procesar.")
            perfiles.write("\n]\n")
            if evidencias is not None:
                evidencias.write("\n]\n")

    print(f"Perfiles generados: {cantidad}. Registros sin texto omitidos: {omitidos}.")


def procesar_txt(entrada, salida, evidencia):
    with entrada.open(encoding="utf-8-sig", newline="") as archivo:
        texto = archivo.read()
    if not texto.strip():
        raise ValueError("El archivo de entrada está vacío.")

    resultado = extraer_habilidades(texto)
    perfil = construir_perfil(
        texto, PERFIL_ID, TIPO_DATO, FUENTE_DATASET, FILA_ORIGEN,
        CATEGORIA_CONFIRMADA, resultado_habilidades=resultado,
    )
    if evidencia is not None:
        escribir_json(evidencia, {"perfil_id": perfil["perfil_id"], **resultado})
    escribir_json(salida, perfil)


def main():
    carpeta = Path(__file__).resolve().parent
    entrada = (carpeta / RUTA_ENTRADA).resolve()
    salida = (carpeta / RUTA_SALIDA).resolve()
    evidencia = (carpeta / RUTA_EVIDENCIA).resolve() if RUTA_EVIDENCIA else None

    rutas = [entrada, salida] if evidencia is None else [entrada, salida, evidencia]
    if len(set(rutas)) != len(rutas):
        raise SystemExit("Las rutas de entrada, perfiles y evidencia deben ser distintas.")

    try:
        extension = entrada.suffix.lower()
        if extension == ".csv":
            procesar_csv(entrada, salida, evidencia)
        elif extension == ".txt":
            procesar_txt(entrada, salida, evidencia)
        else:
            raise ValueError("La entrada debe tener extensión .csv o .txt.")
    except (OSError, ValueError, RuntimeError, csv.Error) as error:
        raise SystemExit(f"No se pudo generar el perfil: {error}") from error

    print(f"JSON generado: {salida}")
    if evidencia is not None:
        print(f"Evidencia de habilidades: {evidencia}")


if __name__ == "__main__":
    main()
