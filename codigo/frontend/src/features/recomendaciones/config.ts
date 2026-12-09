import { DEFAULT_METHOD, METHODS, type RecommendationMethod } from '../../shared/api/recommendations';

const configuredStandardMethod: unknown = import.meta.env.VITE_CVERTEX_METODO_ESTANDAR;

export const STANDARD_METHOD =
  (Object.keys(METHODS) as RecommendationMethod[]).find((method) => method === configuredStandardMethod) ?? DEFAULT_METHOD;
