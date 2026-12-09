export class ApiError extends Error {
  constructor(message: string, readonly status?: number) {
    super(message);
    this.name = 'ApiError';
  }
}

export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

export function operationError(status: number, detail: unknown): string {
  if (status === 410) return 'Este registro expiró y ya no puede recuperarse. Vuelve al perfil para iniciar uno nuevo.';
  if (status === 404) return 'El registro solicitado ya no está disponible.';
  if (status === 409) return typeof detail === 'string' ? detail : 'El estado cambió. Consulta los datos actuales e inténtalo de nuevo.';
  if (status === 502) return 'El modelo devolvió un resultado inválido. Puedes reintentar cuando corresponda.';
  if (status === 503) return 'El modelo o servicio necesario no está disponible en este momento.';
  if (status === 504) return 'El modelo agotó el tiempo de espera.';
  if (typeof detail === 'string' && detail.trim()) return detail;
  if (status === 422 && Array.isArray(detail)) return 'Revisa los datos enviados e inténtalo de nuevo.';
  return 'No se pudo completar la operación. Consulta el estado antes de reintentar.';
}

export async function requestJson(
  url: string,
  options: RequestInit,
  errorMessage: (status: number, detail: unknown, headers: Headers) => string,
): Promise<unknown> {
  let response: Response;

  try {
    response = await fetch(url, options);
  } catch (error) {
    if (options.signal?.aborted) throw error;
    throw new ApiError('No se pudo conectar con CVertex. Tu borrador sigue aquí.');
  }

  const payload: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = isRecord(payload) ? payload.detail : undefined;
    throw new ApiError(errorMessage(response.status, detail, response.headers), response.status);
  }

  return payload;
}
