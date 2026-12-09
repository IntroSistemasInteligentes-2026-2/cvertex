"""Caducidad y limpieza local con SQLite temporal y reloj controlado."""

import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from app.controllers.conversaciones import obtener_servicio_conversaciones
from app.controllers.entrevistas import obtener_servicio_entrevistas
from app.exceptions.conversacion import ConversacionExpirada
from app.exceptions.entrevista import EntrevistaEnConflicto, EntrevistaExpirada
from app.repository.conversaciones import RepositorioConversaciones
from app.repository.entrevistas import RepositorioEntrevistas
from app.repository.temporalidad import RetencionTemporal
from app.service.asistente.conversaciones import ServicioConversaciones
from app.service.entrevistas.servicio import ServicioEntrevistas
from app.service.recomendacion.perfiles import AlmacenPerfiles
from app.domain.perfil_dto import PerfilDTO
from app.exceptions.recomendacion import PerfilNoEncontrado
from main import app


@pytest.fixture
def almacenes(tmp_path):
    tiempo = [1000.0]
    politica = RetencionTemporal(horas=1 / 3600, reloj=lambda: tiempo[0])
    ruta = tmp_path / "temporal.sqlite3"
    return tiempo, ruta, RepositorioEntrevistas(ruta, politica), RepositorioConversaciones(ruta, politica)


def _entrevista(identificador):
    return {"entrevista": {"entrevista_id": identificador}, "perfil": {"habilidades": ["Python"]},
            "respuestas": [{"texto_respuesta": "Texto sintético"}], "transcripciones": [{"audio_ref": "temporal"}]}


def _conversacion(identificador, entrevista_id=None):
    return {"conversacion_id": identificador, "entrevista_id": entrevista_id,
            "perfil": {"habilidades": ["Python"]}, "mensajes": [{"respuesta": "Texto sintético"}]}


def test_vigencia_renovacion_y_expiracion(almacenes):
    tiempo, _, entrevistas, conversaciones = almacenes
    entrevistas.crear(_entrevista("e1"))
    conversaciones.crear(_conversacion("c1"))
    tiempo[0] += 0.5
    sesion, revision = entrevistas.obtener("e1")
    entrevistas.actualizar(sesion, revision)
    documento, revision = conversaciones.obtener("c1")
    conversaciones.actualizar(documento, revision)
    tiempo[0] += 0.6
    assert entrevistas.obtener("e1") is not None
    assert conversaciones.obtener("c1") is not None
    tiempo[0] += 0.5
    with pytest.raises(EntrevistaExpirada):
        entrevistas.obtener("e1")
    with pytest.raises(ConversacionExpirada):
        conversaciones.obtener("c1")


def test_limpieza_solo_vencidos_y_sin_perder_ajenos(almacenes):
    tiempo, ruta, entrevistas, conversaciones = almacenes
    entrevistas.crear(_entrevista("vencida"))
    conversaciones.crear(_conversacion("chat_vencido"))
    tiempo[0] += 0.5
    entrevistas.crear(_entrevista("vigente"))
    conversaciones.crear(_conversacion("chat_vigente"))
    tiempo[0] += 0.6
    assert entrevistas.limpiar_vencidos() == 1
    assert conversaciones.limpiar_vencidos() == 1
    assert entrevistas.limpiar_vencidos() == 0
    assert entrevistas.obtener("vigente") is not None
    assert conversaciones.obtener("chat_vigente") is not None
    with sqlite3.connect(ruta) as conexion:
        assert conexion.execute("SELECT count(*) FROM entrevistas").fetchone()[0] == 1
        assert conexion.execute("SELECT count(*) FROM conversaciones").fetchone()[0] == 1


def test_operaciones_largas_protegidas_y_revision_optimista(almacenes):
    tiempo, _, entrevistas, conversaciones = almacenes
    entrevistas.crear(_entrevista("e1"))
    conversaciones.crear(_conversacion("c1"))
    anterior_e, revision_e = entrevistas.obtener("e1")
    anterior_c, revision_c = conversaciones.obtener("c1")
    entrevistas.proteger("e1", segundos=5)
    conversaciones.proteger("c1", segundos=5)
    tiempo[0] += 2
    assert entrevistas.limpiar_vencidos() == 0
    assert conversaciones.limpiar_vencidos() == 0
    entrevistas.actualizar(anterior_e, revision_e)
    conversaciones.actualizar(anterior_c, revision_c)
    entrevistas.liberar("e1")
    conversaciones.liberar("c1")
    assert entrevistas.obtener("e1")[1] == revision_e + 1
    assert conversaciones.obtener("c1")[1] == revision_c + 1
    with pytest.raises(EntrevistaEnConflicto):
        entrevistas.actualizar(anterior_e, revision_e)


def test_eliminacion_entrevista_incluye_conversacion_vinculada(almacenes):
    _, ruta, entrevistas, conversaciones = almacenes
    entrevistas.crear(_entrevista("e1"))
    entrevistas.crear(_entrevista("e2"))
    conversaciones.crear(_conversacion("c1", "e1"))
    conversaciones.crear(_conversacion("c2", "e2"))
    assert entrevistas.eliminar("e1") is True
    assert entrevistas.eliminar("e1") is False
    assert entrevistas.obtener("e2") is not None
    assert conversaciones.obtener("c2") is not None
    with sqlite3.connect(ruta) as conexion:
        assert conexion.execute("SELECT count(*) FROM conversaciones WHERE id='c1'").fetchone()[0] == 0


def test_caducidad_entrevista_elimina_conversacion_dependiente(almacenes):
    tiempo, ruta, entrevistas, conversaciones = almacenes
    entrevistas.crear(_entrevista("e1"))
    tiempo[0] += 0.5
    conversaciones.crear(_conversacion("c1", "e1"))
    tiempo[0] += 0.6
    with pytest.raises(ConversacionExpirada):
        conversaciones.obtener("c1")
    assert entrevistas.limpiar_vencidos() == 1
    with sqlite3.connect(ruta) as conexion:
        assert conexion.execute("SELECT count(*) FROM conversaciones WHERE id='c1'").fetchone()[0] == 0


def test_eliminacion_protege_operacion_en_curso(almacenes):
    _, _, entrevistas, conversaciones = almacenes
    entrevistas.crear(_entrevista("e1"))
    conversaciones.crear(_conversacion("c1", "e1"))
    conversaciones.proteger("c1")
    with pytest.raises(EntrevistaEnConflicto):
        entrevistas.eliminar("e1")
    conversaciones.liberar("c1")
    assert entrevistas.eliminar("e1") is True


def test_migracion_conserva_registros_anteriores(tmp_path):
    tiempo = [1000.0]
    ruta = tmp_path / "antiguo.sqlite3"
    with sqlite3.connect(ruta) as conexion:
        conexion.execute("CREATE TABLE entrevistas (id TEXT PRIMARY KEY, revision INTEGER NOT NULL, documento TEXT NOT NULL)")
        conexion.execute("CREATE TABLE conversaciones (id TEXT PRIMARY KEY, revision INTEGER NOT NULL, documento TEXT NOT NULL)")
        conexion.execute("INSERT INTO entrevistas VALUES (?, 0, ?)",
                         ("heredada_e", json.dumps(_entrevista("heredada_e"))))
        conexion.execute("INSERT INTO conversaciones VALUES (?, 0, ?)",
                         ("heredada_c", json.dumps(_conversacion("heredada_c"))))
    tiempo[0] += 999999
    nuevas_e = RepositorioEntrevistas(ruta, RetencionTemporal(horas=1 / 3600, reloj=lambda: tiempo[0]))
    nuevas_c = RepositorioConversaciones(ruta, RetencionTemporal(horas=1 / 3600, reloj=lambda: tiempo[0]))
    assert nuevas_e.limpiar_vencidos() == 0
    assert nuevas_c.limpiar_vencidos() == 0
    assert nuevas_e.obtener("heredada_e") is not None
    assert nuevas_c.obtener("heredada_c") is not None


def test_perfil_en_memoria_expira_y_se_renueva():
    tiempo = [1000.0]
    almacen = AlmacenPerfiles(RetencionTemporal(horas=1 / 3600, reloj=lambda: tiempo[0]))
    guardado = almacen.guardar(PerfilDTO(habilidades=["Python"], tipo_dato="ficticio"))
    tiempo[0] += 0.5
    assert almacen.obtener(guardado.perfil_id, guardado.version_perfil).perfil.perfil_id == guardado.perfil_id
    tiempo[0] += 0.6
    assert almacen.obtener(guardado.perfil_id, guardado.version_perfil).perfil.perfil_id == guardado.perfil_id
    tiempo[0] += 1.1
    with pytest.raises(PerfilNoEncontrado):
        almacen.obtener(guardado.perfil_id, guardado.version_perfil)
    assert almacen.limpiar_vencidos() == 0


def test_http_expirado_y_borrado_explicito(almacenes):
    tiempo, _, entrevistas, conversaciones = almacenes
    entrevistas.crear(_entrevista("e1"))
    conversaciones.crear(_conversacion("c1"))
    app.dependency_overrides[obtener_servicio_entrevistas] = lambda: ServicioEntrevistas(None, entrevistas)
    app.dependency_overrides[obtener_servicio_conversaciones] = lambda: ServicioConversaciones(None, entrevistas, conversaciones, None)
    try:
        with TestClient(app) as cliente:
            tiempo[0] += 2
            assert cliente.get("/entrevistas/e1").status_code == 410
            assert cliente.get("/asistente/conversaciones/c1").status_code == 410
            assert cliente.delete("/asistente/conversaciones/c1").status_code == 204
            assert cliente.delete("/entrevistas/e1").status_code == 204
            assert cliente.get("/entrevistas/e1").status_code == 404
    finally:
        app.dependency_overrides.clear()
