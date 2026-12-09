import { ApiError, isRecord, requestJson } from './client';
import type { DataType, ProfileReference, ReviewedProfile } from './profiles';

export const DEFAULT_METHOD = 'tfidf';

export const METHODS = {
  tfidf: { label: 'TF-IDF', description: 'Ordena por similitud entre las palabras de tu perfil y las de la oferta.' },
  embeddings: { label: 'E5 semántico', description: 'Ordena por similitud de significado entre tu perfil y la oferta.' },
  embeddings_con_requisitos: {
    label: 'E5 con requisitos',
    description: 'Prioriza las ofertas con menos incumplimientos comprobados. Después aplica la similitud semántica.',
  },
} as const;

export type RecommendationMethod = keyof typeof METHODS;

export interface RequirementCheck {
  requisito: string;
  estado: 'cumple' | 'no_cumple' | 'sin_evidencia';
  valor_perfil: string | number | null;
  valor_requerido: string | number | null;
}

export interface Recommendation {
  vacante_id: string;
  version_vacante: number;
  posicion: number;
  cargo: string;
  ubicacion: string | null;
  modalidad: 'remoto' | 'presencial' | 'hibrido' | 'no_especificado';
  experiencia_minima_meses: number | null;
  puntaje_similitud: number;
  comprobaciones_requisitos: RequirementCheck[];
  tipo_dato: DataType;
}

export interface RecommendationRanking extends ProfileReference {
  ejecucion_id: string;
  metodo: RecommendationMethod;
  version_modelo: string;
  resultados: Recommendation[];
}

function errorMessage(status: number, detail: unknown, method: RecommendationMethod) {
  if (status === 404) {
    return 'El perfil anterior ya no está disponible. Puedes confirmar el borrador como un perfil nuevo.';
  }
  if (status === 409) {
    return 'Otra edición actualizó este perfil. Tu borrador sigue aquí y puedes confirmarlo como un perfil nuevo.';
  }
  if (status === 503 && method !== DEFAULT_METHOD) {
    return `No se pudo ejecutar ${METHODS[method].label} en este momento. Tu borrador sigue aquí.`;
  }
  if (status >= 500) {
    return 'El servicio de recomendaciones no está disponible en este momento. Tu borrador sigue aquí.';
  }
  if (typeof detail === 'string' && detail.trim()) return detail;
  if (status === 422) return 'Revisa las habilidades, la experiencia y el tipo de datos del perfil.';

  return 'No se pudo solicitar el ranking. Revisa el perfil e inténtalo de nuevo.';
}

export async function requestRecommendations(
  profile: ReviewedProfile,
  method: RecommendationMethod,
  reference?: ProfileReference,
): Promise<RecommendationRanking> {
  const query = new URLSearchParams({ metodo: method });
  const payload = await requestJson(`/api/recomendaciones?${query}`, {
    method: 'POST',
    headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
    body: JSON.stringify({ ...profile, ...reference }),
  }, (status, detail) => errorMessage(status, detail, method));

  if (
    !isRecord(payload) ||
    typeof payload.perfil_id !== 'string' ||
    !Number.isInteger(payload.version_perfil) ||
    typeof payload.ejecucion_id !== 'string' ||
    payload.metodo !== method ||
    typeof payload.version_modelo !== 'string' ||
    !Array.isArray(payload.resultados)
  ) {
    throw new ApiError('CVertex devolvió una respuesta inesperada. Tu borrador sigue aquí.');
  }

  return payload as unknown as RecommendationRanking;
}
