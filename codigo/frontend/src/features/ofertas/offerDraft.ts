import type { ExternalOffer } from '../../shared/api/offers';
import { splitEntries } from '../perfil/profileDraft';

export interface OfferDraft {
  title: string;
  description: string;
  skills: string;
  months: string;
  sourceName: string;
  sourceUrl: string;
}

export const emptyOfferDraft: OfferDraft = {
  title: '',
  description: '',
  skills: '',
  months: '',
  sourceName: '',
  sourceUrl: '',
};

export type OfferErrors = Partial<Record<keyof OfferDraft, string>>;

export function reviewOfferDraft(draft: OfferDraft): { offer: ExternalOffer } | { errors: OfferErrors } {
  const errors: OfferErrors = {};
  const skills = splitEntries(draft.skills);
  const monthsText = draft.months.trim();
  const months = monthsText === '' ? null : Number(monthsText);
  const sourceName = draft.sourceName.trim();
  const sourceUrl = draft.sourceUrl.trim();

  if (!draft.title.trim() || [...draft.title].length > 160) errors.title = 'Escribe un cargo de hasta 160 caracteres.';
  if ([...draft.description].length > 20_000) {
    errors.description = 'La descripción admite hasta 20.000 caracteres.';
  } else if ([...draft.description.normalize('NFC').trim().replace(/\s+/gu, ' ')].length < 40) {
    errors.description = 'Pega una descripción de al menos 40 caracteres.';
  }
  if (skills.length > 40 || skills.some((skill) => [...skill].length > 100)) {
    errors.skills = 'Puedes indicar hasta 40 habilidades, con un máximo de 100 caracteres por habilidad.';
  }
  if (months !== null && (!/^\d+$/u.test(monthsText) || !Number.isSafeInteger(months))) {
    errors.months = 'Escribe un número entero de meses a partir de cero.';
  }
  if ([...draft.sourceName].length > 160) errors.sourceName = 'El nombre de la fuente admite hasta 160 caracteres.';
  if (sourceUrl) {
    try {
      const url = new URL(sourceUrl);
      if (!['https:', 'http:'].includes(url.protocol) || !url.hostname || [...sourceUrl].length > 2048) {
        errors.sourceUrl = 'Usa una URL HTTP o HTTPS de hasta 2.048 caracteres.';
      }
    } catch {
      errors.sourceUrl = 'Usa una URL HTTP o HTTPS válida.';
    }
  }
  if (Object.keys(errors).length) return { errors };

  return {
    offer: {
      cargo: draft.title.trim(),
      descripcion: draft.description.trim(),
      habilidades_requeridas: skills,
      experiencia_minima_meses: months,
      fuente: sourceName || sourceUrl ? { nombre: sourceName || null, url: sourceUrl || null } : null,
    },
  };
}
