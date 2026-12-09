from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse

from app.configuration.settings import PROJECT_ROOT, settings
from app.controllers import asistente, conversaciones, entrevistas, helloworld, ofertas, recomendaciones, skills, voz
from app.exceptions.errors import CVError
from app.utils.app_logger import AppLogger

app = FastAPI(title=settings.app_name, version="0.1.0")
app.include_router(helloworld.router)
app.include_router(skills.router)
app.include_router(recomendaciones.router)
app.include_router(asistente.router)
app.include_router(conversaciones.router)
app.include_router(entrevistas.router)
app.include_router(voz.router)
app.include_router(ofertas.router)
logger = AppLogger(__file__)


@app.exception_handler(CVError)
async def handle_cv_error(request: Request, error: CVError) -> JSONResponse:
    if error.status_code >= 500:
        logger.error("%s %s | HTTP %s | %s", request.method, request.url.path,
                     error.status_code, error.codigo or type(error).__name__)
    headers = {"X-CVertex-Error-Code": error.codigo} if error.codigo else None
    return JSONResponse(status_code=error.status_code, content={"detail": str(error)}, headers=headers)


@app.get("/", include_in_schema=False)
def interfaz() -> FileResponse:
    return FileResponse(PROJECT_ROOT / "app" / "static" / "index.html", media_type="text/html")
