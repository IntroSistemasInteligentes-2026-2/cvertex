import unicodedata


def limpiar_texto(texto: str) -> str:
    """Limpia caracteres de extracción sin perder las líneas del CV."""
    texto = unicodedata.normalize("NFC", texto)
    texto = texto.replace("\r\n", "\n").replace("\r", "\n")
    texto = texto.replace("\u00a0", " ").replace("\x00", "")
    return "\n".join(linea.rstrip() for linea in texto.split("\n")).strip()
