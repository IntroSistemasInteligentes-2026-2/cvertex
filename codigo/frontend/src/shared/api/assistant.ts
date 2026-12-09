import { ApiError, isRecord, operationError, requestJson } from './client';
import type { ProfileReference, ReviewedProfile } from './profiles';
import type { Recommendation, RecommendationMethod } from './recommendations';

export interface AssistantEvidence {
  evidencia_id: string;
  origen: 'perfil' | 'vacante' | 'recomendacion';
  campo: string;
  entidad_id: string;
  version: string | number | null;
  valor: string;
}

export interface AssistantAnswer {
  version_esquema: '1.0.0';
  estado: 'respondida' | 'informacion_insuficiente';
  respuesta: string;
  evidencias: AssistantEvidence[];
  advertencias: string[];
  perfil_id: string;
  version_perfil: number;
  vacante_id: string;
  version_vacante: number;
  ejecucion_id: string;
  metodo_recomendacion: string;
  modelo: string;
  version_modelo: string | null;
  version_prompt: string;
  intentos_inferencia: number;
  tiempo_inferencia_segundos: number;
}

export async function askAssistant(
  profile: ReviewedProfile & ProfileReference,
  vacancy: Recommendation,
  method: RecommendationMethod,
  question: string,
  signal?: AbortSignal,
): Promise<AssistantAnswer> {
  const payload = await requestJson('/api/asistente/consultar', {
    method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json' }, signal,
    body: JSON.stringify({ perfil: profile, vacante_id: vacancy.vacante_id,
      version_vacante: vacancy.version_vacante, metodo_recomendacion: method, pregunta: question }),
  }, operationError);
  if (!isRecord(payload) || payload.version_esquema !== '1.0.0' ||
      !['respondida', 'informacion_insuficiente'].includes(String(payload.estado)) ||
      typeof payload.respuesta !== 'string' || !Array.isArray(payload.evidencias) ||
      !Array.isArray(payload.advertencias) || payload.vacante_id !== vacancy.vacante_id ||
      payload.version_vacante !== vacancy.version_vacante || payload.perfil_id !== profile.perfil_id ||
      payload.version_perfil !== profile.version_perfil || payload.metodo_recomendacion !== method) {
    throw new ApiError('CVertex devolvió una explicación que no corresponde a esta selección.');
  }
  return payload as unknown as AssistantAnswer;
}
