#!/usr/bin/env python3
"""Convert the Hugging Face resume/job CSV files to CVertex JSON.

Examples:
    python convertir_dataset_matching.py cv.csv
    python convertir_dataset_matching.py job.csv
    python convertir_dataset_matching.py cv.csv --output perfiles_prueba.json
    python convertir_dataset_matching.py cv.csv --incluir-embeddings

The script uses only Python's standard library. It detects the input schema:
cv.csv becomes perfiles.json; job.csv becomes vacantes.json. It deliberately
does not convert candidate rows into vacancies (or job rows into profiles).
"""

from __future__ import annotations

import argparse
import ast
import csv
import json
import math
import re
import sys
from pathlib import Path
from typing import Any


SCHEMA_VERSION = "1.0.0"
DATASET_NAME = "Shresth786/job-resume-matching"

PROFILE_COLUMNS = {"candidate_id", "resume_text", "clean_skills_json"}
JOB_COLUMNS = {"job_id", "job_title", "job_description", "clean_skills_json"}


def clean_text(value: Any) -> str | None:
    """Trim surrounding whitespace and normalize spaces without joining lines."""
    if value is None:
        return None
    text = str(value).replace("\r\n", "\n").replace("\r", "\n")
    text = "\n".join(re.sub(r"[\t ]+", " ", line).strip() for line in text.split("\n"))
    text = text.strip()
    if not text or text.casefold() in {"nan", "none", "null", "n/a"}:
        return None
    return text


def parse_number(value: Any, field_name: str, row_number: int) -> float | None:
    text = clean_text(value)
    if text is None:
        return None
    try:
        number = float(text)
    except ValueError as exc:
        raise ValueError(f"Fila {row_number}: '{field_name}' no es numérico: {text!r}") from exc
    if not math.isfinite(number):
        return None
    return number


def parse_list(value: Any, field_name: str, row_number: int) -> list[str]:
    """Parse a JSON/list string; fall back to splitting a plain-text skill field."""
    text = clean_text(value)
    if text is None:
        return []

    parsed: Any
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        try:
            # Some CSV exports use Python-style single-quoted lists.
            parsed = ast.literal_eval(text)
        except (ValueError, SyntaxError):
            parsed = None

    if isinstance(parsed, list):
        values = parsed
    elif parsed is None and field_name == "clean_skills":
        values = re.split(r"[,;|\n]", text)
    else:
        raise ValueError(
            f"Fila {row_number}: '{field_name}' debe contener una lista de textos."
        )

    result: list[str] = []
    seen: set[str] = set()
    for item in values:
        if not isinstance(item, str):
            continue
        skill = clean_text(item)
        if skill:
            skill = skill.casefold()
            if skill not in seen:
                result.append(skill)
                seen.add(skill)
    return result


def parse_embedding(value: Any, row_number: int) -> list[float] | None:
    text = clean_text(value)
    if text is None:
        return None
    try:
        values = json.loads(text)
    except json.JSONDecodeError:
        try:
            values = ast.literal_eval(text)
        except (ValueError, SyntaxError) as exc:
            raise ValueError(f"Fila {row_number}: no se pudo leer el embedding.") from exc
    if not isinstance(values, (list, tuple)):
        raise ValueError(f"Fila {row_number}: el embedding no es una lista.")
    vector = [float(x) for x in values]
    if not vector or not all(math.isfinite(x) for x in vector):
        raise ValueError(f"Fila {row_number}: el embedding está vacío o contiene valores inválidos.")
    return vector


def read_csv(path: Path) -> tuple[list[dict[str, str]], set[str]]:
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file)
            if not reader.fieldnames:
                raise ValueError("El CSV está vacío o no tiene encabezados.")
            headers = {name.strip() for name in reader.fieldnames if name}
            rows = [{(key or "").strip(): value for key, value in row.items()} for row in reader]
    except OSError as exc:
        raise ValueError(f"No se pudo abrir el archivo: {path}") from exc
    return rows, headers


def detect_kind(headers: set[str]) -> str:
    if PROFILE_COLUMNS.issubset(headers):
        return "perfil"
    if JOB_COLUMNS.issubset(headers):
        return "vacante"
    raise ValueError(
        "No reconozco las columnas del archivo. Se espera un CSV de perfiles "
        "(candidate_id, resume_text, clean_skills_json) o de vacantes "
        "(job_id, job_title, job_description, clean_skills_json)."
    )


def convert_profile(row: dict[str, str], row_number: int, include_embeddings: bool) -> dict[str, Any]:
    candidate_id = clean_text(row.get("candidate_id"))
    resume_text = clean_text(row.get("resume_text"))
    if not candidate_id or not resume_text:
        raise ValueError(f"Fila {row_number}: candidate_id y resume_text son obligatorios.")

    years = parse_number(row.get("years_experience"), "years_experience", row_number)
    experience_months = round(years * 12) if years is not None else None
    profile: dict[str, Any] = {
        "perfil_id": candidate_id,
        "version_perfil": 1,
        "texto_perfil": resume_text,
        "habilidades": parse_list(
            row.get("clean_skills_json") or row.get("clean_skills"),
            "clean_skills_json" if clean_text(row.get("clean_skills_json")) else "clean_skills",
            row_number,
        ),
        "educacion_texto": clean_text(row.get("education_text")),
        "experiencia_texto": clean_text(row.get("experience_text")),
        "experiencia_meses": experience_months,
        "cargo_objetivo": clean_text(row.get("target_position")),
        "categoria_perfil": clean_text(row.get("inferred_category")),
        "ubicaciones_preferidas": [],
        "modalidades_preferidas": [],
        "tipo_dato": "dataset",
        "fuente_dataset": DATASET_NAME,
        "fila_origen": int(row["source_row"]) if clean_text(row.get("source_row")) else row_number - 2,
    }
    if include_embeddings:
        profile["embedding_precalculado"] = parse_embedding(row.get("embedding"), row_number)
    return profile


def convert_job(row: dict[str, str], row_number: int, include_embeddings: bool) -> dict[str, Any]:
    job_id = clean_text(row.get("job_id"))
    title = clean_text(row.get("job_title"))
    description = clean_text(row.get("job_description"))
    if not job_id or not title or not description:
        raise ValueError(f"Fila {row_number}: job_id, job_title y job_description son obligatorios.")

    years = parse_number(row.get("years_required"), "years_required", row_number)
    job: dict[str, Any] = {
        "vacante_id": job_id,
        "version_vacante": 1,
        "cargo": title,
        "texto_vacante": description,
        "habilidades_requeridas": parse_list(
            row.get("clean_skills_json") or row.get("clean_skills"),
            "clean_skills_json" if clean_text(row.get("clean_skills_json")) else "clean_skills",
            row_number,
        ),
        "experiencia_minima_meses": round(years * 12) if years is not None else None,
        "ubicacion": None,
        "modalidad": "no_especificado",
        "fuente_url": None,
        "fecha_consulta": None,
        "categoria_vacante": clean_text(row.get("category")),
        "requisitos_educacion": clean_text(row.get("education_text")),
        "texto_procesado": clean_text(row.get("job_text")),
        "tipo_dato": "dataset",
        "fuente_dataset": DATASET_NAME,
    }
    if include_embeddings:
        job["embedding_precalculado"] = parse_embedding(row.get("embedding"), row_number)
    return job


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Convierte cv.csv a perfiles.json o job.csv a vacantes.json."
    )
    parser.add_argument("csv_entrada", type=Path, help="Ruta del cv.csv o job.csv")
    parser.add_argument("--output", "-o", type=Path, help="Ruta JSON; por defecto usa el nombre correspondiente")
    parser.add_argument(
        "--incluir-embeddings",
        action="store_true",
        help="Incluye los vectores existentes. Por defecto se omiten para que Brayan los gestione en el recomendador.",
    )
    args = parser.parse_args()

    try:
        rows, headers = read_csv(args.csv_entrada)
        kind = detect_kind(headers)
        default_name = "perfiles.json" if kind == "perfil" else "vacantes.json"
        output_path = args.output or args.csv_entrada.with_name(default_name)
        if kind == "perfil" and output_path.name == "vacantes.json":
            raise ValueError("cv.csv contiene perfiles; su salida debe llamarse perfiles.json, no vacantes.json.")
        if kind == "vacante" and output_path.name == "perfiles.json":
            raise ValueError("job.csv contiene ofertas; su salida debe llamarse vacantes.json, no perfiles.json.")

        converter = convert_profile if kind == "perfil" else convert_job
        records = [converter(row, row_number, args.incluir_embeddings) for row_number, row in enumerate(rows, start=2)]
        id_field = "perfil_id" if kind == "perfil" else "vacante_id"
        ids = [record[id_field] for record in records]
        if len(ids) != len(set(ids)):
            raise ValueError(f"Hay valores repetidos en {id_field}; revisa el CSV antes de convertirlo.")

        payload = {
            "version_esquema": SCHEMA_VERSION,
            "fuente_dataset": DATASET_NAME,
            "registros": records,
        }
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Convertidos {len(records)} registros de {kind} en: {output_path}")
        return 0
    except (ValueError, KeyError, OSError, TypeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
