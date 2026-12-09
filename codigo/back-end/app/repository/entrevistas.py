"""Sesiones locales en SQLite; documentos privados fuera de las salidas de notebooks."""

import json
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from app.exceptions.entrevista import EntrevistaAlmacenamientoFallido, EntrevistaEnConflicto, EntrevistaExpirada
from app.repository.temporalidad import RetencionTemporal, preparar_columnas, vigente


class RepositorioEntrevistas:
    def __init__(self, ruta: Path, retencion: RetencionTemporal | None = None):
        self.ruta = Path(ruta)
        self.retencion = retencion or RetencionTemporal()
        try:
            self.ruta.parent.mkdir(parents=True, exist_ok=True)
            with self._conexion() as conexion:
                conexion.execute("CREATE TABLE IF NOT EXISTS entrevistas (id TEXT PRIMARY KEY, revision INTEGER NOT NULL, documento TEXT NOT NULL)")
                preparar_columnas(conexion, "entrevistas")
        except (sqlite3.Error, OSError) as exc:
            raise EntrevistaAlmacenamientoFallido("No se pudo preparar el almacenamiento de entrevistas.") from exc

    @contextmanager
    def _conexion(self):
        with closing(sqlite3.connect(self.ruta, timeout=10)) as conexion:
            conexion.execute("PRAGMA busy_timeout=10000")
            with conexion:
                yield conexion

    def crear(self, sesion: dict) -> None:
        self.limpiar_vencidos()
        try:
            with self._conexion() as conexion:
                conexion.execute("INSERT INTO entrevistas (id, revision, documento, expira_en) VALUES (?, 0, ?, ?)",
                                 (sesion["entrevista"]["entrevista_id"], json.dumps(sesion, ensure_ascii=False, allow_nan=False),
                                  self.retencion.ahora() + self.retencion.segundos))
        except sqlite3.IntegrityError as exc:
            raise EntrevistaEnConflicto("El identificador de entrevista ya existe.") from exc
        except sqlite3.Error as exc:
            raise EntrevistaAlmacenamientoFallido("No se pudo guardar la entrevista.") from exc

    def obtener(self, entrevista_id: str) -> tuple[dict, int] | None:
        try:
            with self._conexion() as conexion:
                fila = conexion.execute("SELECT documento, revision, expira_en, protegido_hasta FROM entrevistas WHERE id = ?",
                                        (entrevista_id,)).fetchone()
            if fila and not vigente(fila[2], fila[3], self.retencion.ahora()):
                raise EntrevistaExpirada("La entrevista expiró. Inicia una nueva desde tu perfil confirmado.")
            if fila:
                self.limpiar_vencidos(excluir_id=entrevista_id)
            return (json.loads(fila[0]), fila[1]) if fila else None
        except (sqlite3.Error, ValueError) as exc:
            raise EntrevistaAlmacenamientoFallido("No se pudo recuperar la entrevista.") from exc

    def actualizar(self, sesion: dict, revision: int) -> None:
        try:
            with self._conexion() as conexion:
                cursor = conexion.execute(
                    "UPDATE entrevistas SET documento = ?, revision = revision + 1, "
                    "expira_en = CASE WHEN expira_en IS NULL THEN NULL ELSE ? END "
                    "WHERE id = ? AND revision = ? AND (expira_en IS NULL OR expira_en > ? OR protegido_hasta > ?)",
                    (json.dumps(sesion, ensure_ascii=False, allow_nan=False), self.retencion.ahora() + self.retencion.segundos,
                     sesion["entrevista"]["entrevista_id"], revision, self.retencion.ahora(), self.retencion.ahora()),
                )
                if cursor.rowcount != 1:
                    raise EntrevistaEnConflicto("La entrevista cambió durante esta operación; consulta su estado y reintenta.")
        except sqlite3.Error as exc:
            raise EntrevistaAlmacenamientoFallido("No se pudo actualizar la entrevista.") from exc

    def proteger(self, entrevista_id: str, segundos: float = 1800) -> None:
        ahora = self.retencion.ahora()
        try:
            with self._conexion() as conexion:
                cursor = conexion.execute(
                    "UPDATE entrevistas SET protecciones = protecciones + 1, "
                    "protegido_hasta = max(coalesce(protegido_hasta, 0), ?) "
                    "WHERE id = ? AND (expira_en IS NULL OR expira_en > ? OR protegido_hasta > ?)",
                    (ahora + segundos, entrevista_id, ahora, ahora),
                )
                if cursor.rowcount != 1:
                    raise EntrevistaEnConflicto("La entrevista ya no está disponible para esta operación.")
        except sqlite3.Error as exc:
            raise EntrevistaAlmacenamientoFallido("No se pudo proteger la entrevista en curso.") from exc

    def liberar(self, entrevista_id: str) -> None:
        try:
            with self._conexion() as conexion:
                conexion.execute(
                    "UPDATE entrevistas SET protecciones = max(protecciones - 1, 0), "
                    "protegido_hasta = CASE WHEN protecciones <= 1 THEN NULL ELSE protegido_hasta END WHERE id = ?",
                    (entrevista_id,),
                )
        except sqlite3.Error as exc:
            raise EntrevistaAlmacenamientoFallido("No se pudo cerrar la operación de entrevista.") from exc

    def renovar(self, entrevista_id: str) -> None:
        """Una consulta válida del chatbot renueva la fuente sin alterar revision ni JSON."""
        ahora = self.retencion.ahora()
        try:
            with self._conexion() as conexion:
                cursor = conexion.execute(
                    "UPDATE entrevistas SET expira_en = CASE WHEN expira_en IS NULL THEN NULL ELSE ? END "
                    "WHERE id = ? AND (expira_en IS NULL OR expira_en > ? OR protegido_hasta > ?)",
                    (ahora + self.retencion.segundos, entrevista_id, ahora, ahora),
                )
                if cursor.rowcount != 1:
                    raise EntrevistaExpirada("La entrevista vinculada ya no está disponible.")
        except sqlite3.Error as exc:
            raise EntrevistaAlmacenamientoFallido("No se pudo renovar la entrevista vinculada.") from exc

    @staticmethod
    def _eliminar_vinculadas(conexion, entrevista_id: str, ahora: float) -> None:
        if not conexion.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='conversaciones'").fetchone():
            return
        columnas = {fila[1] for fila in conexion.execute("PRAGMA table_info(conversaciones)")}
        ocupadas = (conexion.execute(
            "SELECT 1 FROM conversaciones WHERE json_extract(documento, '$.entrevista_id') = ? "
            "AND protegido_hasta > ? LIMIT 1", (entrevista_id, ahora),
        ).fetchone() if "protegido_hasta" in columnas else None)
        if ocupadas:
            raise EntrevistaEnConflicto("Hay una conversación vinculada en curso; intenta después.")
        conexion.execute("DELETE FROM conversaciones WHERE json_extract(documento, '$.entrevista_id') = ?",
                         (entrevista_id,))

    def eliminar(self, entrevista_id: str) -> bool:
        ahora = self.retencion.ahora()
        try:
            with self._conexion() as conexion:
                fila = conexion.execute("SELECT protegido_hasta FROM entrevistas WHERE id = ?", (entrevista_id,)).fetchone()
                if not fila:
                    return False
                if fila[0] is not None and fila[0] > ahora:
                    raise EntrevistaEnConflicto("La entrevista está en uso; intenta después.")
                self._eliminar_vinculadas(conexion, entrevista_id, ahora)
                conexion.execute("DELETE FROM entrevistas WHERE id = ?", (entrevista_id,))
                return True
        except sqlite3.Error as exc:
            raise EntrevistaAlmacenamientoFallido("No se pudo eliminar la entrevista.") from exc

    def limpiar_vencidos(self, *, excluir_id: str = "") -> int:
        """Limpieza diferida; nunca afecta registros heredados ni operaciones protegidas."""
        ahora = self.retencion.ahora()
        try:
            with self._conexion() as conexion:
                ids = [fila[0] for fila in conexion.execute(
                    "SELECT id FROM entrevistas WHERE expira_en <= ? AND (protegido_hasta IS NULL OR protegido_hasta <= ?) "
                    "AND id != ? LIMIT 100",
                    (ahora, ahora, excluir_id),
                )]
                eliminadas = 0
                for entrevista_id in ids:
                    try:
                        self._eliminar_vinculadas(conexion, entrevista_id, ahora)
                    except EntrevistaEnConflicto:
                        continue
                    conexion.execute("DELETE FROM entrevistas WHERE id = ?", (entrevista_id,))
                    eliminadas += 1
                return eliminadas
        except sqlite3.Error as exc:
            raise EntrevistaAlmacenamientoFallido("No se pudo limpiar el almacenamiento temporal.") from exc
