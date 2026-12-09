"""Persistencia SQLite con actualización condicional para el historial del chatbot."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path

from app.exceptions.conversacion import ConversacionAlmacenamientoFallido, ConversacionEnConflicto, ConversacionExpirada
from app.repository.temporalidad import RetencionTemporal, preparar_columnas, vigente


class RepositorioConversaciones:
    def __init__(self, ruta: Path, retencion: RetencionTemporal | None = None):
        self.ruta = Path(ruta)
        self.retencion = retencion or RetencionTemporal()
        try:
            self.ruta.parent.mkdir(parents=True, exist_ok=True)
            with closing(sqlite3.connect(self.ruta, timeout=10)) as conexion:
                conexion.execute("CREATE TABLE IF NOT EXISTS conversaciones (id TEXT PRIMARY KEY, revision INTEGER NOT NULL, documento TEXT NOT NULL)")
                preparar_columnas(conexion, "conversaciones")
                conexion.commit()
        except (sqlite3.Error, OSError) as exc:
            raise ConversacionAlmacenamientoFallido("No se pudo preparar el historial.") from exc

    def obtener(self, conversacion_id: str) -> tuple[dict, int] | None:
        try:
            with closing(sqlite3.connect(self.ruta, timeout=10)) as conexion:
                fila = conexion.execute("SELECT documento, revision, expira_en, protegido_hasta FROM conversaciones WHERE id = ?",
                                        (conversacion_id,)).fetchone()
                if fila and not vigente(fila[2], fila[3], self.retencion.ahora()):
                    raise ConversacionExpirada("La conversación expiró. Inicia una nueva desde tu perfil confirmado.")
                if fila:
                    documento = json.loads(fila[0])
                    entrevista_id = documento.get("entrevista_id")
                    if entrevista_id:
                        vinculada = conexion.execute("SELECT expira_en, protegido_hasta FROM entrevistas WHERE id = ?",
                                                      (entrevista_id,)).fetchone()
                        if not vinculada or not vigente(vinculada[0], vinculada[1], self.retencion.ahora()):
                            raise ConversacionExpirada("La entrevista vinculada expiró o ya no está disponible.")
            if not fila:
                return None
            self.limpiar_vencidos(excluir_id=conversacion_id)
            return documento, fila[1]
        except (sqlite3.Error, ValueError) as exc:
            raise ConversacionAlmacenamientoFallido("No se pudo leer el historial.") from exc

    def crear(self, documento: dict) -> None:
        self.limpiar_vencidos()
        try:
            with closing(sqlite3.connect(self.ruta, timeout=10)) as conexion:
                with conexion:
                    conexion.execute("INSERT INTO conversaciones (id, revision, documento, expira_en) VALUES (?, 0, ?, ?)",
                                     (documento["conversacion_id"], json.dumps(documento, ensure_ascii=False, allow_nan=False),
                                      self.retencion.ahora() + self.retencion.segundos))
        except sqlite3.IntegrityError as exc:
            raise ConversacionEnConflicto("La conversación ya existe.") from exc
        except sqlite3.Error as exc:
            raise ConversacionAlmacenamientoFallido("No se pudo guardar la conversación.") from exc

    def actualizar(self, documento: dict, revision: int) -> None:
        try:
            with closing(sqlite3.connect(self.ruta, timeout=10)) as conexion:
                with conexion:
                    cursor = conexion.execute(
                        "UPDATE conversaciones SET documento = ?, revision = revision + 1, "
                        "expira_en = CASE WHEN expira_en IS NULL THEN NULL ELSE ? END "
                        "WHERE id = ? AND revision = ? AND (expira_en IS NULL OR expira_en > ? OR protegido_hasta > ?)",
                        (json.dumps(documento, ensure_ascii=False, allow_nan=False), self.retencion.ahora() + self.retencion.segundos,
                         documento["conversacion_id"], revision, self.retencion.ahora(), self.retencion.ahora()),
                    )
                    if cursor.rowcount != 1:
                        raise ConversacionEnConflicto("La conversación cambió; recupera el historial y reintenta.")
        except sqlite3.Error as exc:
            raise ConversacionAlmacenamientoFallido("No se pudo actualizar el historial.") from exc

    def proteger(self, conversacion_id: str, segundos: float = 1800) -> None:
        ahora = self.retencion.ahora()
        try:
            with closing(sqlite3.connect(self.ruta, timeout=10)) as conexion:
                with conexion:
                    cursor = conexion.execute(
                        "UPDATE conversaciones SET protecciones = protecciones + 1, "
                        "protegido_hasta = max(coalesce(protegido_hasta, 0), ?) "
                        "WHERE id = ? AND (expira_en IS NULL OR expira_en > ? OR protegido_hasta > ?)",
                        (ahora + segundos, conversacion_id, ahora, ahora),
                    )
                    if cursor.rowcount != 1:
                        raise ConversacionEnConflicto("La conversación ya no está disponible para esta operación.")
        except sqlite3.Error as exc:
            raise ConversacionAlmacenamientoFallido("No se pudo proteger la conversación en curso.") from exc

    def liberar(self, conversacion_id: str) -> None:
        try:
            with closing(sqlite3.connect(self.ruta, timeout=10)) as conexion:
                with conexion:
                    conexion.execute(
                        "UPDATE conversaciones SET protecciones = max(protecciones - 1, 0), "
                        "protegido_hasta = CASE WHEN protecciones <= 1 THEN NULL ELSE protegido_hasta END WHERE id = ?",
                        (conversacion_id,),
                    )
        except sqlite3.Error as exc:
            raise ConversacionAlmacenamientoFallido("No se pudo cerrar la operación de conversación.") from exc

    def eliminar(self, conversacion_id: str) -> bool:
        try:
            with closing(sqlite3.connect(self.ruta, timeout=10)) as conexion:
                with conexion:
                    fila = conexion.execute("SELECT protegido_hasta FROM conversaciones WHERE id = ?", (conversacion_id,)).fetchone()
                    if not fila:
                        return False
                    if fila[0] is not None and fila[0] > self.retencion.ahora():
                        raise ConversacionEnConflicto("La conversación está en uso; intenta después.")
                    conexion.execute("DELETE FROM conversaciones WHERE id = ?", (conversacion_id,))
                    return True
        except sqlite3.Error as exc:
            raise ConversacionAlmacenamientoFallido("No se pudo eliminar la conversación.") from exc

    def limpiar_vencidos(self, *, excluir_id: str = "") -> int:
        ahora = self.retencion.ahora()
        try:
            with closing(sqlite3.connect(self.ruta, timeout=10)) as conexion:
                with conexion:
                    ids = [fila[0] for fila in conexion.execute(
                        "SELECT id FROM conversaciones WHERE expira_en <= ? "
                        "AND (protegido_hasta IS NULL OR protegido_hasta <= ?) AND id != ? LIMIT 100",
                        (ahora, ahora, excluir_id))]
                    for conversacion_id in ids:
                        conexion.execute("DELETE FROM conversaciones WHERE id = ?", (conversacion_id,))
                    return len(ids)
        except sqlite3.Error as exc:
            raise ConversacionAlmacenamientoFallido("No se pudo limpiar el historial temporal.") from exc
