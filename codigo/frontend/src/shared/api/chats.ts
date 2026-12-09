import { ApiError, isRecord, operationError, requestJson } from './client';
import type { ProfileReference, ReviewedProfile } from './profiles';
import type { Recommendation, RecommendationMethod } from './recommendations';

export interface ChatEvidence {
  evidencia_id: string;
  origen: 'perfil' | 'vacante' | 'recomendacion' | 'entrevista';
  campo: string;
  entidad_id: string;
  version: string | number | null;
  valor: string;
}

export interface ChatMessage {
  mensaje_id: string;
  texto_usuario: string;
  respuesta: string;
  estado: 'respondida' | 'informacion_insuficiente';
  evidencias: ChatEvidence[];
  advertencias: string[];
  modelo: string;
  version_prompt: string;
  intentos_inferencia: number;
  creado_en: string;
}

export interface ChatView {
  version_esquema: '1.0.0';
  conversacion_id: string;
  creado_en: string;
  actualizado_en: string;
  estado: 'lista' | 'procesando';
  perfil_id: string;
  version_perfil: number;
  vacante_id: string | null;
  version_vacante: number | null;
  entrevista_id: string | null;
  metodo_recomendacion: RecommendationMethod;
  mensajes: ChatMessage[];
}

function validChat(value: unknown): ChatView {
  if (!isRecord(value) || value.version_esquema !== '1.0.0' ||
      typeof value.conversacion_id !== 'string' || !Array.isArray(value.mensajes) ||
      !['lista', 'procesando'].includes(String(value.estado))) {
    throw new ApiError('CVertex devolvió una conversación fuera de contrato.');
  }
  return value as unknown as ChatView;
}

export async function createChat(
  context: { profile?: ReviewedProfile & ProfileReference; method?: RecommendationMethod;
    vacancy?: Recommendation; interviewId?: string },
): Promise<ChatView> {
  const body = context.interviewId ? { entrevista_id: context.interviewId } : {
    perfil: context.profile, metodo_recomendacion: context.method,
    vacante_id: context.vacancy?.vacante_id, version_vacante: context.vacancy?.version_vacante,
  };
  return validChat(await requestJson('/api/asistente/conversaciones', {
    method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    body: JSON.stringify(body),
  }, operationError));
}

export async function getChat(id: string, signal?: AbortSignal): Promise<ChatView> {
  return validChat(await requestJson(`/api/asistente/conversaciones/${encodeURIComponent(id)}`, {
    method: 'GET', headers: { Accept: 'application/json' }, signal,
  }, operationError));
}

export async function deleteChat(id: string): Promise<void> {
  await requestJson(`/api/asistente/conversaciones/${encodeURIComponent(id)}`, {
    method: 'DELETE',
  }, operationError);
}

export async function sendChatMessage(id: string, messageId: string, text: string): Promise<ChatView> {
  const result = validChat(await requestJson(`/api/asistente/conversaciones/${encodeURIComponent(id)}/mensajes`, {
    method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    body: JSON.stringify({ mensaje_id: messageId, texto: text }),
  }, operationError));
  if (result.conversacion_id !== id || !result.mensajes.some((message) => message.mensaje_id === messageId)) {
    throw new ApiError('La respuesta no corresponde al mensaje enviado.');
  }
  return result;
}
