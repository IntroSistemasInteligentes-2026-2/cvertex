import { ApiError, isRecord, requestJson } from './client';

export type DataType = 'real' | 'ficticio';

export interface ProfileReference {
  perfil_id: string;
  version_perfil: number;
}

interface ProfileFields {
  habilidades: string[];
  cargo_objetivo: string | null;
  experiencia_meses: number | null;
  descripcion_profesional: string | null;
  educacion_texto: string | null;
  experiencia_texto: string | null;
  ubicaciones_preferidas: string[];
  modalidades_preferidas: string[];
}

export interface ReviewedProfile extends ProfileFields {
  perfil_id?: string;
  tipo_dato: DataType;
}

export interface ExtractedProfile extends ProfileFields {
  perfil_id: string | null;
  version_perfil: number | null;
}

export const MAX_CV_BYTES = 10 * 1024 * 1024;

function extractionError(status: number, _detail: unknown, headers: Headers) {
  switch (headers.get('X-CVertex-Error-Code')) {
    case 'jobicy_no_configurado':
      return 'La extracción de CV aún no está configurada. Puedes completar tu perfil manualmente.';
    case 'jobicy_dependencias_ausentes':
      return 'Faltan componentes de extracción en el servidor. Puedes continuar con el perfil manual.';
    case 'jobicy_carga_fallida':
      return 'No se pudo iniciar la extracción de CV. Puedes continuar manualmente.';
    case 'jobicy_procesamiento_fallido':
      return 'No se pudo procesar este CV. Prueba con otro PDF con texto seleccionable o continúa manualmente.';
  }
  if (status === 503) return 'La extracción de CV no está disponible. Puedes continuar con el perfil manual.';
  if (status === 413) return 'El PDF supera los límites de extracción.';
  if (status === 422) return 'Selecciona un PDF válido con texto seleccionable.';
  return 'No se pudo extraer el CV. Tu borrador sigue aquí.';
}

export async function extractProfile(file: File, signal: AbortSignal): Promise<ExtractedProfile> {
  const body = new FormData();
  body.append('file', file);

  const payload = await requestJson('/api/skills', {
    method: 'POST',
    headers: { Accept: 'application/json' },
    body,
    signal,
  }, extractionError);

  if (
    !isRecord(payload) ||
    !Array.isArray(payload.habilidades) ||
    !Array.isArray(payload.ubicaciones_preferidas) ||
    !Array.isArray(payload.modalidades_preferidas)
  ) {
    throw new ApiError('CVertex devolvió una extracción inesperada. Tu borrador sigue aquí.');
  }

  return payload as unknown as ExtractedProfile;
}
