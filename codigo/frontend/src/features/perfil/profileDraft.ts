import type { DataType, ExtractedProfile, ReviewedProfile } from '../../shared/api/profiles';

export type ExtractableField = 'role' | 'experience' | 'description' | 'education' | 'experienceText' | 'locations' | 'modalities';

type DraftOrigin = { kind: 'manual' } | {
  kind: 'pdf';
  fileName: string;
  extractionId: string | null;
  suggestions: string[];
  selectedSuggestions: string[];
  extracted: Record<ExtractableField, string | null>;
};

export interface ProfileDraft {
  skills: string;
  role: string;
  experience: string;
  description: string;
  education: string;
  experienceText: string;
  locations: string;
  modalities: string;
  dataType: DataType | '';
  origin: DraftOrigin;
}

export const emptyDraft: ProfileDraft = {
  skills: '',
  role: '',
  experience: '',
  description: '',
  education: '',
  experienceText: '',
  locations: '',
  modalities: '',
  dataType: '',
  origin: { kind: 'manual' },
};

export type DraftField = Exclude<keyof ProfileDraft, 'origin'>;
export type DraftErrors = Partial<Record<DraftField, string>>;

export function splitEntries(text: string) {
  return text.split(/[,\n]/).map((entry) => entry.trim()).filter(Boolean);
}

export function skillKey(skill: string) {
  return skill.trim().replace(/\s+/gu, ' ').toLowerCase().normalize('NFC');
}

export function uniqueSkills(skills: string[]) {
  const distinct = new Map<string, string>();
  for (const skill of skills) {
    const key = skillKey(skill);
    if (key && !distinct.has(key)) distinct.set(key, skill.trim());
  }
  return [...distinct.values()];
}

export function draftFromExtraction(draft: ProfileDraft, profile: ExtractedProfile, fileName: string): ProfileDraft {
  const extracted: Record<ExtractableField, string | null> = {
    role: profile.cargo_objetivo,
    experience: profile.experiencia_meses === null ? null : String(profile.experiencia_meses),
    description: profile.descripcion_profesional,
    education: profile.educacion_texto,
    experienceText: profile.experiencia_texto,
    locations: profile.ubicaciones_preferidas.join(', ') || null,
    modalities: profile.modalidades_preferidas.join(', ') || null,
  };
  return {
    ...draft,
    role: extracted.role ?? draft.role,
    experience: extracted.experience ?? draft.experience,
    description: extracted.description ?? draft.description,
    education: extracted.education ?? draft.education,
    experienceText: extracted.experienceText ?? draft.experienceText,
    locations: extracted.locations ?? draft.locations,
    modalities: extracted.modalities ?? draft.modalities,
    origin: {
      kind: 'pdf',
      fileName,
      extractionId: profile.perfil_id,
      suggestions: uniqueSkills(profile.habilidades),
      selectedSuggestions: [],
      extracted,
    },
  };
}

export function reviewDraft(draft: ProfileDraft): { profile: ReviewedProfile } | { errors: DraftErrors } {
  const skills = uniqueSkills(splitEntries(draft.skills));
  const months = draft.experience.trim() === '' ? null : Number(draft.experience);
  const errors: DraftErrors = {};

  if (!skills.some((skill) => /[\p{L}\p{N}]/u.test(skill))) {
    errors.skills = 'Escribe al menos una habilidad.';
  }
  if (months !== null && (!Number.isSafeInteger(months) || months < 0)) {
    errors.experience = 'Escribe un número entero de meses a partir de 0.';
  }
  if ([...draft.description].length > 500) errors.description = 'Usa 500 caracteres o menos.';
  if (!draft.dataType) errors.dataType = 'Selecciona el tipo de datos de tu perfil.';
  if (Object.keys(errors).length || !draft.dataType) return { errors };

  return {
    profile: {
      perfil_id: draft.origin.kind === 'pdf' ? draft.origin.extractionId ?? undefined : undefined,
      habilidades: skills,
      cargo_objetivo: draft.role.trim() || null,
      experiencia_meses: months,
      descripcion_profesional: draft.description.trim() || null,
      educacion_texto: draft.education.trim() || null,
      experiencia_texto: draft.experienceText.trim() || null,
      ubicaciones_preferidas: splitEntries(draft.locations),
      modalidades_preferidas: splitEntries(draft.modalities),
      tipo_dato: draft.dataType,
    },
  };
}
