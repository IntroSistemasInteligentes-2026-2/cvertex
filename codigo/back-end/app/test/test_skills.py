import unittest
from io import BytesIO
from unittest.mock import patch

from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app.configuration.settings import settings
from app.exceptions.errors import ModeloNoDisponible
from main import app


def generar_cv_pdf(con_texto: bool = True) -> bytes:
    writer = PdfWriter()
    pagina = writer.add_blank_page(width=612, height=792)
    if con_texto:
        pagina[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({
                NameObject("/F1"): DictionaryObject({
                    NameObject("/Type"): NameObject("/Font"),
                    NameObject("/Subtype"): NameObject("/Type1"),
                    NameObject("/BaseFont"): NameObject("/Helvetica"),
                }),
            }),
        })
        capa = DecodedStreamObject()
        capa.set_data(
            b"BT /F1 12 Tf 72 720 Td 18 TL"
            b" (Target position: Software Developer) Tj T*"
            b" (Skills: Python, SQL, Docker.) Tj T*"
            b" (Experience: May 2019 to Oct 2019. Built Python APIs.) Tj T*"
            b" (Education: B.Tech in Computer Science.) Tj ET"
        )
        pagina.replace_contents(capa)

    salida = BytesIO()
    writer.write(salida)
    return salida.getvalue()


class TestCVApi(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def subir_pdf(self, contenido: bytes):
        return self.client.post("/skills", files={"file": ("cv.pdf", contenido, "application/pdf")})

    def test_hello_world(self):
        respuesta = self.client.get("/helloworld")
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json(), {"message": "Hello World"})

    @patch("app.service.str_cv_a_perfil._extraer_habilidades", return_value=["Python", "SQL"])
    def test_extrae_perfil_completo(self, extraer_habilidades):
        respuesta = self.subir_pdf(generar_cv_pdf())
        self.assertEqual(respuesta.status_code, 200, respuesta.text)
        perfil = respuesta.json()
        self.assertEqual(perfil["habilidades"], ["Python", "SQL"])
        self.assertEqual(perfil["cargo_objetivo"], "Software Developer")
        self.assertEqual(perfil["experiencia_meses"], 5)
        self.assertIn("Built Python APIs", perfil["experiencia_texto"])
        self.assertIn("Computer Science", perfil["educacion_texto"])
        self.assertIsNone(perfil["categoria_perfil"])
        self.assertTrue(perfil["perfil_id"].startswith("perfil_"))
        self.assertIn("Skills: Python", extraer_habilidades.call_args.args[0])

    def test_archivo_invalido(self):
        self.assertEqual(self.subir_pdf(b"No es un PDF.").status_code, 422)

    def test_pdf_sin_texto(self):
        self.assertEqual(self.subir_pdf(generar_cv_pdf(con_texto=False)).status_code, 422)

    def test_pdf_supera_limite(self):
        with patch.object(settings, "max_pdf_bytes", 10):
            self.assertEqual(self.subir_pdf(generar_cv_pdf()).status_code, 413)

    @patch("app.service.str_cv_a_perfil._extraer_habilidades",
           side_effect=ModeloNoDisponible("Modelo no disponible."))
    def test_modelo_no_disponible(self, _):
        self.assertEqual(self.subir_pdf(generar_cv_pdf()).status_code, 503)
