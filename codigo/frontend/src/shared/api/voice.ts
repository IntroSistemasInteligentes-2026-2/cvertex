import { ApiError, isRecord, operationError, requestJson } from './client';
import { interviewPath, validateInterview, type BoundTranscript, type InterviewView } from './interviews';

export const MAX_AUDIO_BYTES = 10 * 1024 * 1024;
export const MAX_AUDIO_SECONDS = 60;
export const AUDIO_EXTENSIONS = ['wav', 'webm', 'ogg', 'mp3', 'm4a'];

function validateTranscript(payload: unknown, questionId: string): BoundTranscript {
  if (!isRecord(payload) || payload.version_esquema !== '1.0.0' || payload.pregunta_id !== questionId ||
      !isRecord(payload.transcripcion) || typeof payload.transcripcion.transcripcion_id !== 'string' ||
      !['pendiente', 'confirmada', 'corregida'].includes(String(payload.transcripcion.estado_confirmacion))) {
    throw new ApiError('CVertex devolvió una transcripción inesperada. Consulta la entrevista.');
  }
  return payload as unknown as BoundTranscript;
}

export async function uploadAudio(id: string, questionId: string, file: File): Promise<BoundTranscript> {
  const body = new FormData();
  body.append('archivo', file, file.name);
  const payload = await requestJson(`${interviewPath(id)}/preguntas/${encodeURIComponent(questionId)}/transcripciones`, {
    method: 'POST', body,
  }, operationError);
  return validateTranscript(payload, questionId);
}

export async function confirmTranscript(id: string, questionId: string, transcriptId: string, text: string): Promise<InterviewView> {
  const payload = await requestJson(`${interviewPath(id)}/transcripciones/${encodeURIComponent(transcriptId)}/confirmar`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ texto_final: text }),
  }, operationError);
  if (!isRecord(payload) || !isRecord(payload.transcripcion) ||
      payload.transcripcion.pregunta_id !== questionId || !isRecord(payload.transcripcion.transcripcion) ||
      payload.transcripcion.transcripcion.transcripcion_id !== transcriptId) {
    throw new ApiError('La confirmación no corresponde a esta pregunta. Consulta la entrevista.');
  }
  return validateInterview(payload.entrevista, id);
}
