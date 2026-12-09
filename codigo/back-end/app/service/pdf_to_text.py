from io import BytesIO

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from app.configuration.settings import settings
from app.exceptions.errors import PDFDemasiadoGrande, PDFInvalido
from app.utils.text import limpiar_texto


def pdf_to_text(contenido: bytes) -> str:
    """Extrae texto de un PDF en memoria y conserva la separación entre páginas."""
    if len(contenido) > settings.max_pdf_bytes:
        raise PDFDemasiadoGrande("El PDF supera el tamaño permitido.")
    if not contenido.startswith(b"%PDF-"):
        raise PDFInvalido("El archivo debe ser un PDF válido.")

    paginas = []
    cantidad_caracteres = 0
    try:
        lector = PdfReader(BytesIO(contenido))
        if lector.is_encrypted:
            raise PDFInvalido("El PDF está protegido. Sube una copia sin contraseña.")
        if len(lector.pages) > settings.max_pdf_pages:
            raise PDFDemasiadoGrande("El PDF supera el máximo de páginas permitido.")

        for pagina in lector.pages:
            texto = limpiar_texto(pagina.extract_text() or "")
            if texto:
                cantidad_caracteres += len(texto) + bool(paginas)
                if cantidad_caracteres > settings.max_cv_chars:
                    raise PDFDemasiadoGrande("El texto del PDF supera el límite permitido.")
                paginas.append(texto)
    except (PyPdfError, ValueError, NotImplementedError) as error:
        raise PDFInvalido("No se pudo leer el PDF.") from error

    if not paginas:
        raise PDFInvalido("El PDF no contiene texto extraíble. Usa un PDF con texto seleccionable.")
    return "\n".join(paginas)
