import { ApiError, isRecord, operationError, requestJson } from './client';
import type { ProfileReference, ReviewedProfile } from './profiles';
import type { Recommendation, RecommendationMethod } from './recommendations';

export type InterviewEngine = 'llm' | 'reglas';
export type AnswerMode = 'texto' | 'voz';
export type InterviewState = 'preparada' | 'en_curso' | 'finalizada' | 'error';
export type Criterion = 'pertinencia' | 'cobertura' | 'razonamiento' | 'claridad';
export type Scores = Record<Criterion, number>;

export interface InterviewQuestion {
  pregunta_id: string;
  orden: number;
  texto_pregunta: string;
  requisito_evaluado: string;
  rubrica: Record<Criterion, string>;
}
export interface InterviewRecord {
  entrevista_id: string;
  perfil_id: string;
  version_perfil: number;
  vacante_id: string;
  version_vacante: number;
  estado: InterviewState;
  version_rubrica: string;
  preguntas: InterviewQuestion[];
}
export interface InterviewAnswer {
  respuesta_id: string;
  entrevista_id: string;
  pregunta_id: string;
  texto_respuesta: string;
  origen_respuesta: AnswerMode;
  transcripcion_id: string | null;
}
export interface InterviewEvaluation {
  respuesta_id: string;
  pregunta_id: string;
  version_rubrica: string;
  puntajes: Scores;
  fortalezas: string[];
  omisiones: string[];
  sugerencia_mejora: string;
}
export interface InterviewSummary {
  entrevista_id: string;
  respuestas_evaluadas: number;
  promedio_por_criterio: Record<Criterion, number | null>;
  fortalezas: string[];
  acciones_mejora: string[];
}
export interface Transcript {
  transcripcion_id: string;
  audio_ref: string;
  texto_transcrito: string | null;
  texto_final: string | null;
  idioma: string | null;
  origen_idioma: 'configurado' | 'detectado' | null;
  modelo: string;
  dispositivo: 'cpu';
  tipo_computo: 'int8' | 'float32';
  estado_procesamiento: 'generada' | 'fallida';
  estado_confirmacion: 'pendiente' | 'confirmada' | 'corregida' | 'no_aplica';
  segmentos: { inicio: number; fin: number; texto: string }[];
  duracion_audio_segundos: number | null;
  tiempo_transcripcion_segundos: number | null;
  advertencias: string[];
  error: { codigo: string; detalle: string } | null;
}
export interface BoundTranscript { pregunta_id: string; transcripcion: Transcript }
export interface InterviewView {
  version_esquema: '1.0.0';
  motor: InterviewEngine;
  metodo_generacion?: 'qwen3' | 'reglas' | 'respaldo_reglas' | null;
  vacante_cargo: string;
  modalidad_respuesta: AnswerMode;
  entrevista: InterviewRecord;
  respuestas: InterviewAnswer[];
  evaluaciones: InterviewEvaluation[];
  resumen: InterviewSummary | null;
  transcripciones: BoundTranscript[];
}

export function interviewPath(id: string) { return `/api/entrevistas/${encodeURIComponent(id)}`; }

export function validateInterview(payload: unknown, id?: string): InterviewView {
  if (!isRecord(payload) || payload.version_esquema !== '1.0.0' || !isRecord(payload.entrevista) ||
      typeof payload.entrevista.entrevista_id !== 'string' ||
      (id !== undefined && payload.entrevista.entrevista_id !== id) ||
      !Array.isArray(payload.entrevista.preguntas) || !Array.isArray(payload.respuestas) ||
      !Array.isArray(payload.evaluaciones) || !Array.isArray(payload.transcripciones) ||
      !['texto', 'voz'].includes(String(payload.modalidad_respuesta))) {
    throw new ApiError('CVertex devolvió una entrevista inesperada. Consulta de nuevo su estado.');
  }
  return payload as unknown as InterviewView;
}

export async function createInterview(
  profile: ReviewedProfile & ProfileReference, vacancy: Recommendation,
  method: RecommendationMethod, count: number, engine: InterviewEngine, mode: AnswerMode,
  signal?: AbortSignal,
): Promise<InterviewView> {
  const payload = await requestJson('/api/entrevistas', {
    method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json' }, signal,
    body: JSON.stringify({ perfil: profile, vacante_id: vacancy.vacante_id,
      version_vacante: vacancy.version_vacante, metodo_recomendacion: method,
      cantidad_preguntas: count, motor: engine, modalidad_respuesta: mode }),
  }, operationError);
  const view = validateInterview(payload);
  if (view.entrevista.vacante_id !== vacancy.vacante_id ||
      view.entrevista.version_vacante !== vacancy.version_vacante ||
      view.entrevista.perfil_id !== profile.perfil_id ||
      view.entrevista.version_perfil !== profile.version_perfil || view.modalidad_respuesta !== mode) {
    throw new ApiError('La entrevista creada no corresponde al ranking seleccionado.');
  }
  return view;
}

export async function getInterview(id: string, signal?: AbortSignal): Promise<InterviewView> {
  return validateInterview(await requestJson(interviewPath(id), { method: 'GET', signal }, operationError), id);
}

export async function deleteInterview(id: string): Promise<void> {
  await requestJson(interviewPath(id), { method: 'DELETE' }, operationError);
}

export async function saveTextAnswers(id: string, answers: { pregunta_id: string; texto_respuesta: string }[]): Promise<InterviewView> {
  return validateInterview(await requestJson(`${interviewPath(id)}/respuestas`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ respuestas: answers }),
  }, operationError), id);
}

export async function evaluateInterview(id: string, retry = false): Promise<InterviewView> {
  const query = retry ? '?reintentar_pendientes=true' : '';
  return validateInterview(await requestJson(`${interviewPath(id)}/evaluar${query}`, {
    method: 'POST',
  }, operationError), id);
}
