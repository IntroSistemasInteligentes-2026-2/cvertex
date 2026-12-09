"""Extrae el perfil y las habilidades de un CV escrito en la variable input."""

import json
import re
import sys
from functools import lru_cache
from pathlib import Path
from uuid import uuid4


# Reemplaza el ejemplo por el texto completo de tu CV.
input = """MANUELMARTINEZ
Software Developer — Backend Engineering — Microservices & Software Architecture
Bogota, Colombia 
+57 3005679327 
/manuel-martinez-661492222 
Professional Summary
mmartinezve@unal.edu.co
/MuelitasVil
Software Engineer and Technical Lead with 2+ years of experience focused on planning, modernizing, and
maintaining enterprise software systems while continuously optimizing core quality attributes. Demonstrates
comprehensive full-stack expertise across all software layers, including backend APIs (Java Spring Boot, Python
FastAPI, Go), web and mobile frontends (React, React Native), relational and NoSQL databases (PostgreSQL,
MySQL, DynamoDB), and cloud infrastructure (AWS, Azure, Docker). Leverages strong communication skills to
present complex technical ideas, gather and analyze business requirements, and guide teams in translating
them into concrete, maintainable software solutions.
Experience
Evolution Consulting S.A.S
Software Developer / Technical Lead (Full-time)
july 2024– july 2026
bogota, colombia
Refactored core system architecture from 64 to 24 microservices by regrouping domain responsibilities,
reducing AWS infrastructure costs by 50% and accelerating response times for new feature developments
and bug fixes.
Delivered a previously stalled payroll calculation system serving 250+ administrative employees within 1
month of taking technical leadership, recovering project velocity with a reduced headcount.
Led a team of 6 developers, restructuring sprint planning and enforcing Clean Code practices to double
sprint task completion rate and improve delivery predictability.
Architected configurable approval and request creation workflows using the Strategy Pattern in Spring Boot
and FastAPI to support multi-tenant business logic.
Technologies: Java, Spring Boot, Go, Python, FastAPI, Node.js, Apollo Server, AWS, DynamoDB.
National Digital Strategy Directorate– National University of Colombia
present
Software Developer (Part-time)
august 2024
bogota, colombia
Automated Google Workspace organizational structure generation across 9 campuses, serving 60,000+
students and 7,000+ administrative staff via a MySQL and Python/FastAPI pipeline.
Reduced total process execution time from weeks to under 5 minutes (covering end-to-end data ingestion,
structure generation, and GAM synchronization), eliminating manual CSV manipulation.
Technologies: Python, FastAPI, Flask, MySQL, GAM, Google Workspace.
Trazii / Trazabilidad S.A.S
Full Stack Developer (Full-time)
october 2023– may 2024
bogota, colombia
Engineered a dynamic bulk ingestion module in FastAPI and PostgreSQL, enabling processing of complete
farm livestock inventories into a dynamic metadata-driven model.
Implemented automated real-time error tracking and email alerts, resolving technical incidents proactively
before client reporting and significantly boosting platform reliability.
Developedbackend,web,andmobilefeatures for livestock traceability, including cattle insemination records
via React Native Expo, deployed on Azure Virtual Machines.
Technologies: Python, FastAPI, Flask, React Native Expo, PostgreSQL, Azure, Docker.
Technical Skills
Backend Development:
Primary Languages & Frameworks: Java (Spring Boot), Python (FastAPI, Flask)[cite: 3, 4].
Additional: Go, JavaScript, NestJS, Apollo Server.
Databases: PostgreSQL, MySQL, DynamoDB[cite: 3, 4].
Software Architecture: Microservices, Clean Architecture, Design Patterns (Strategy Pattern), API Gateway.
Cloud &DevOps:
Platforms: AWS, Azure, GCP.
Infrastructure & Deployment: Docker, S3, VPC, Load Balancing.
Software Engineering:
Practices: Unit Testing, Integration Testing, Functional Testing, End-to-End Testing, Agile.
Tools: Git, GitHub, Postman, Swagger/OpenAPI, SonarQube.
Education
National University of Colombia
2020– 2026
B.Sc. in Systems and Computing Engineering expected graduation: 2026 — bogota, colombia
National University of Colombia
Modular Diploma in Software Architecture and Quality
2026
bogota, colombia
Academic and Personal Projects
COOL Compiler
academic project– national university of colombia
Developed lexical analysis, syntax parsing, and semantic validation components for the COOL programming
language using formal language theory, grammar validation, type checking, and scope management.
Strengthened algorithmic thinking, memory management, and low-level software design principles.
Common Metamodel for Large-Scale Software Architecture personal architecture project
Designed aformal metamodel to simulate and analyzesystem-of-systems software architectures and evaluate
component dependencies.
Additional Experience
Programming Tutor– Independent / Tus Clases Platform
2022– 2023
Taught programming fundamentals and problem-solving to students and professionals, strengthening
technical communication and mentoring skills.
AutonomicJump Participant– AutonomicJump
march 2023– may 2023
Solved advanced programming challenges in uncommon languages, strengthening adaptability, code reading,
and algorithmic problem-solving skills.
Languages
Spanish
English
Native
Upper-Intermediate (B2+)– Assessed under the IELTS framework at National University of
Colombia (fluent in technical documentation, architectural discussions, and code reviews)
"""

# Las rutas relativas parten de la carpeta del script.
RUTA_SALIDA = Path("perfil_jobicy.json")
RUTA_MODELO = Path("job-skills-extractor")
RUTA_EVIDENCIA = Path("habilidades_evidencia_perfil_jobicy.json")  # Usa None para omitirla.
MODO_HABILIDADES = "balanced"  # También puedes usar "precision".
HILOS_CPU = 4
USAR_GPU = True  # Requiere onnxruntime-gpu y una GPU NVIDIA compatible.
PROVEEDOR_GPU = "CUDAExecutionProvider"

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
def cargar_extractor(ruta_modelo, hilos, usar_gpu, proveedor_gpu):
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

    # Jobicy crea por defecto una sesión de CPU. Configuramos los proveedores
    # antes de instanciarlo para reutilizar la API original del modelo.
    import onnxruntime as ort

    if usar_gpu:
        disponibles = ort.get_available_providers()
        if proveedor_gpu not in disponibles:
            raise RuntimeError(
                f"{proveedor_gpu} no está disponible. Instala una versión "
                "compatible de onnxruntime-gpu y verifica CUDA/cuDNN."
            )
        proveedores = [proveedor_gpu, "CPUExecutionProvider"]
    else:
        proveedores = ["CPUExecutionProvider"]

    clase_original = ort.InferenceSession

    def crear_sesion(ruta_modelo_onnx, *args, **kwargs):
        kwargs["providers"] = proveedores
        return clase_original(ruta_modelo_onnx, *args, **kwargs)

    ort.InferenceSession = crear_sesion
    try:
        return SkillExtractor(model_dir=ruta_modelo, threads=hilos)
    finally:
        ort.InferenceSession = clase_original


def extraer_habilidades(texto):
    carpeta = Path(__file__).resolve().parent
    ruta_modelo = (carpeta / RUTA_MODELO).resolve()
    extractor = cargar_extractor(ruta_modelo, HILOS_CPU, USAR_GPU, PROVEEDOR_GPU)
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


def main():
    texto = input
    if not texto.strip():
        raise SystemExit("Pega el texto del CV en la variable input.")

    carpeta = Path(__file__).resolve().parent
    salida = (carpeta / RUTA_SALIDA).resolve()
    evidencia = (carpeta / RUTA_EVIDENCIA).resolve() if RUTA_EVIDENCIA else None
    if evidencia == salida:
        raise SystemExit("El perfil y la evidencia deben tener rutas distintas.")

    try:
        resultado = extraer_habilidades(texto)
        perfil = construir_perfil(texto, resultado_habilidades=resultado)
        escribir_json(salida, perfil)
        if evidencia is not None:
            escribir_json(evidencia, {"perfil_id": perfil["perfil_id"], **resultado})
    except (OSError, ValueError, RuntimeError) as error:
        raise SystemExit(f"No se pudo generar el perfil: {error}") from error

    print(f"JSON generado: {salida}")
    if evidencia is not None:
        print(f"Evidencia de habilidades: {evidencia}")


if __name__ == "__main__":
    main()
