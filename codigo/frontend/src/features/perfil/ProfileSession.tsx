import { createContext, useContext, useRef, useState, type ReactNode } from 'react';
import { ApiError } from '../../shared/api/client';
import type { ExtractedProfile, ProfileReference, ReviewedProfile } from '../../shared/api/profiles';
import {
  requestRecommendations, type RecommendationMethod, type RecommendationRanking,
} from '../../shared/api/recommendations';
import { STANDARD_METHOD } from '../recomendaciones/config';
import { draftFromExtraction, emptyDraft, skillKey, splitEntries, uniqueSkills, type DraftField, type ProfileDraft } from './profileDraft';

interface ConfirmedProfile {
  draft: ProfileDraft;
  profile: ReviewedProfile;
  reference: ProfileReference;
}

type RequestSource = 'profile' | 'ranking';

type RankingState =
  | { kind: 'idle'; method: RecommendationMethod }
  | { kind: 'loading'; method: RecommendationMethod }
  | { kind: 'error'; method: RecommendationMethod; source: RequestSource; error: ApiError }
  | { kind: 'ready'; method: RecommendationMethod; ranking: RecommendationRanking };

interface ProfileSession {
  draft: ProfileDraft;
  updateDraft: <Field extends DraftField>(field: Field, value: ProfileDraft[Field]) => void;
  applyExtraction: (profile: ExtractedProfile, fileName: string) => void;
  toggleSuggestedSkill: (skill: string) => void;
  removeSkill: (skill: string) => void;
  confirmed: ConfirmedProfile | null;
  hasDraftChanges: boolean;
  result: RankingState;
  academicResult: RankingState | null;
  confirmDraft: (profile: ReviewedProfile, asNew?: boolean) => Promise<boolean>;
  changeMethod: (method: RecommendationMethod) => Promise<boolean>;
}

const SessionContext = createContext<ProfileSession | null>(null);

export function ProfileSessionProvider({ children }: { children: ReactNode }) {
  const [draft, setDraft] = useState<ProfileDraft>(emptyDraft);
  const [confirmed, setConfirmed] = useState<ConfirmedProfile | null>(null);
  const [result, setResult] = useState<RankingState>({ kind: 'idle', method: STANDARD_METHOD });
  const [academicResult, setAcademicResult] = useState<RankingState | null>(null);
  const sending = useRef(false);
  const hasDraftChanges = confirmed !== null && (Object.keys(draft) as (keyof ProfileDraft)[]).some(
    (field) => draft[field] !== confirmed.draft[field],
  );

  function updateDraft<Field extends DraftField>(field: Field, value: ProfileDraft[Field]) {
    setDraft((previous) => {
      const next = { ...previous, [field]: value };
      if (field !== 'skills' || previous.origin.kind !== 'pdf') return next;
      const keys = new Set(splitEntries(next.skills).map(skillKey));
      const selectedSuggestions = previous.origin.selectedSuggestions.filter((skill) => keys.has(skillKey(skill)));
      return selectedSuggestions.length === previous.origin.selectedSuggestions.length
        ? next
        : { ...next, origin: { ...previous.origin, selectedSuggestions } };
    });
  }

  function applyExtraction(profile: ExtractedProfile, fileName: string) {
    setDraft((previous) => draftFromExtraction(previous, profile, fileName));
  }

  function editSkill(skill: string, canAdd: boolean) {
    setDraft((previous) => {
      const { origin } = previous;
      const skills = uniqueSkills(splitEntries(previous.skills));
      const key = skillKey(skill);
      const present = skills.some((value) => skillKey(value) === key);
      if (!present && (!canAdd || origin.kind !== 'pdf' || !origin.suggestions.includes(skill))) return previous;
      const nextSkills = present ? skills.filter((value) => skillKey(value) !== key) : [...skills, skill];
      const nextOrigin = origin.kind === 'pdf' ? {
        ...origin,
        selectedSuggestions: present
          ? origin.selectedSuggestions.filter((value) => skillKey(value) !== key)
          : [...origin.selectedSuggestions, skill],
      } : origin;
      return {
        ...previous,
        skills: nextSkills.join('\n'),
        origin: nextOrigin,
      };
    });
  }

  async function requestRanking(
    snapshot: { draft: ProfileDraft; profile: ReviewedProfile; reference?: ProfileReference },
    method: RecommendationMethod,
    source: RequestSource,
  ) {
    if (sending.current) return false;
    sending.current = true;
    const setRanking = source === 'profile' ? setResult : setAcademicResult;
    setRanking({ kind: 'loading', method });

    try {
      const ranking = await requestRecommendations(snapshot.profile, method, snapshot.reference);
      const reference = { perfil_id: ranking.perfil_id, version_perfil: ranking.version_perfil };
      if (source === 'profile') {
        if (reference.perfil_id !== confirmed?.reference.perfil_id ||
            reference.version_perfil !== confirmed?.reference.version_perfil) setAcademicResult(null);
        setConfirmed({ ...snapshot, reference });
      } else if (reference.perfil_id !== snapshot.reference?.perfil_id ||
                 reference.version_perfil !== snapshot.reference.version_perfil) {
        throw new ApiError('La versión confirmada cambió. Vuelve a Mi perfil para revisar y confirmar tus datos.', 409);
      }
      setRanking({ kind: 'ready', method: ranking.metodo, ranking });
      return true;
    } catch (failure) {
      setRanking({
        kind: 'error',
        method,
        source,
        error: failure instanceof ApiError
          ? failure
          : new ApiError('No se pudo obtener el ranking. Tu borrador sigue aquí.'),
      });
      return false;
    } finally {
      sending.current = false;
    }
  }

  function confirmDraft(profile: ReviewedProfile, asNew = false) {
    return requestRanking({ profile, draft, reference: asNew ? undefined : confirmed?.reference }, STANDARD_METHOD, 'profile');
  }

  function changeMethod(method: RecommendationMethod) {
    return confirmed ? requestRanking(confirmed, method, 'ranking') : Promise.resolve(false);
  }

  return (
    <SessionContext.Provider value={{
      draft, updateDraft, applyExtraction,
      toggleSuggestedSkill: (skill) => editSkill(skill, true),
      removeSkill: (skill) => editSkill(skill, false),
      confirmed, hasDraftChanges, result, academicResult, confirmDraft, changeMethod,
    }}>
      {children}
    </SessionContext.Provider>
  );
}

export function useProfileSession() {
  const context = useContext(SessionContext);
  if (!context) throw new Error('ProfileSessionProvider no está disponible.');
  return context;
}
