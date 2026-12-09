import { ApiError, isRecord, requestJson } from './client';
import type { ProfileReference } from './profiles';
import type { RequirementCheck } from './recommendations';

export interface ExternalOffer {
  cargo: string;
  descripcion: string;
  habilidades_requeridas: string[];
  experiencia_minima_meses: number | null;
  fuente: { nombre: string | null; url: string | null } | null;
}

export type AnalysisWarning =
  | {
    codigo: 'texto_truncado';
    campo: 'perfil' | 'oferta';
    tokens_originales: number;
    limite_tokens: number;
  }
  | { codigo: 'habilidades_no_indicadas'; campo: 'oferta.habilidades_requeridas' }
  | { codigo: 'experiencia_minima_no_indicada'; campo: 'oferta.experiencia_minima_meses' }
  | { codigo: 'fuente_no_verificada'; campo: 'oferta.fuente' };

export interface OfferAnalysis {
  perfil: ProfileReference;
  oferta_temporal_id: string;
  oferta_analizada: ExternalOffer;
  metodo: 'embeddings';
  modelo: string;
  version_modelo: string;
  version_politica: string;
  tipo_similitud: 'coseno_semantico';
  puntaje_similitud: number;
  comprobaciones_requisitos: RequirementCheck[];
  advertencias: AnalysisWarning[];
  fecha_ejecucion: string;
}

const invalidFields: Record<string, string> = {
  cargo: 'Revisa el cargo de la oferta.',
  descripcion: 'Revisa la extensión de la descripción de la oferta.',
  habilidades_requeridas: 'Revisa la cantidad y la extensión de las habilidades indicadas.',
  experiencia_minima_meses: 'Indica la experiencia mínima en meses enteros a partir de cero o déjala en blanco.',
  fuente: 'Revisa el nombre o la URL declarada como fuente.',
  perfil: 'Vuelve a Mi perfil para confirmar qué versión quieres usar.',
};

function analysisError(status: number, detail: unknown) {
  if (status === 404) return 'Esta versión del perfil ya no está disponible. Puedes confirmarla de nuevo en Mi perfil.';
  if (status === 503) return 'E5 no está disponible en este momento. Tu oferta sigue aquí. Puedes volver a intentar.';
  if (status === 422) {
    const first = Array.isArray(detail) ? detail.find(isRecord) : undefined;
    const location: unknown[] = first && Array.isArray(first.loc) ? first.loc : [];
    const field = location.find((segment): segment is string => (
      typeof segment === 'string' && Object.hasOwn(invalidFields, segment)
    ));
    return field ? invalidFields[field] : 'La solicitud tiene datos inválidos. Vuelve a revisar la oferta.';
  }
  return 'No se pudo analizar la oferta. Tu borrador sigue aquí.';
}

export async function requestOfferAnalysis(
  profile: ProfileReference,
  offer: ExternalOffer,
  signal: AbortSignal,
): Promise<OfferAnalysis> {
  const payload = await requestJson('/api/ofertas/analizar', {
    method: 'POST',
    headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
    body: JSON.stringify({ perfil: profile, oferta: offer }),
    signal,
  }, analysisError);

  if (
    !isRecord(payload) ||
    !isRecord(payload.perfil) ||
    payload.perfil.perfil_id !== profile.perfil_id ||
    payload.perfil.version_perfil !== profile.version_perfil ||
    typeof payload.oferta_temporal_id !== 'string' ||
    !isRecord(payload.oferta_analizada) ||
    !Array.isArray(payload.oferta_analizada.habilidades_requeridas) ||
    payload.metodo !== 'embeddings' ||
    payload.tipo_similitud !== 'coseno_semantico' ||
    typeof payload.puntaje_similitud !== 'number' ||
    !Number.isFinite(payload.puntaje_similitud) ||
    Math.abs(payload.puntaje_similitud) > 1 ||
    !Array.isArray(payload.comprobaciones_requisitos) ||
    !Array.isArray(payload.advertencias)
  ) {
    throw new ApiError('CVertex devolvió una respuesta inesperada. Tu oferta sigue aquí.');
  }

  return payload as unknown as OfferAnalysis;
}
