import ArrowBackRounded from '@mui/icons-material/ArrowBackRounded';
import ArrowForwardRounded from '@mui/icons-material/ArrowForwardRounded';
import ExpandMoreRounded from '@mui/icons-material/ExpandMoreRounded';
import FactCheckOutlined from '@mui/icons-material/FactCheckOutlined';
import { Alert, Button, CircularProgress, Typography } from '@mui/material';
import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router';
import { ApiError } from '../../shared/api/client';
import { requestOfferAnalysis, type ExternalOffer, type OfferAnalysis } from '../../shared/api/offers';
import type { ProfileReference } from '../../shared/api/profiles';
import { skillKey, splitEntries, uniqueSkills } from '../perfil/profileDraft';
import { useProfileSession } from '../perfil/ProfileSession';
import { OfferDetails } from './OfferDetails';
import { OfferForm } from './OfferForm';
import { OfferResult } from './OfferResult';
import type { OfferDraft } from './offerDraft';

type Step =
  | { kind: 'edit' }
  | { kind: 'review'; offer: ExternalOffer }
  | { kind: 'result'; analysis: OfferAnalysis };

const stageTitles = {
  edit: 'Datos de la oferta',
  review: 'Revisa la oferta',
  result: 'Resultado del análisis',
};

interface OfferPageProps {
  draft: OfferDraft;
  onDraftChange: (draft: OfferDraft) => void;
}

function ConfirmedOfferAnalysis({ draft, onDraftChange, reference }: OfferPageProps & { reference: ProfileReference }) {
  const [step, setStep] = useState<Step>({ kind: 'edit' });
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const request = useRef<AbortController | null>(null);
  const stageHeading = useRef<HTMLHeadingElement>(null);
  const moved = useRef(false);

  useEffect(() => () => request.current?.abort(), []);
  useEffect(() => {
    if (moved.current) stageHeading.current?.focus();
  }, [step.kind]);

  function move(next: Step) {
    setError(null);
    moved.current = true;
    setStep(next);
  }

  async function analyze(offer: ExternalOffer) {
    if (request.current || error?.status === 404) return;
    const controller = new AbortController();
    request.current = controller;
    setError(null);
    setPending(true);

    try {
      const analysis = await requestOfferAnalysis(reference, offer, controller.signal);
      if (!controller.signal.aborted) move({ kind: 'result', analysis });
    } catch (failure) {
      if (!controller.signal.aborted) {
        setError(failure instanceof ApiError ? failure : new ApiError('No se pudo analizar la oferta. Tu borrador sigue aquí.'));
      }
    } finally {
      request.current = null;
      if (!controller.signal.aborted) setPending(false);
    }
  }

  return (
    <section className="surface profile-surface" aria-labelledby="offer-stage">
      <Typography variant="h2" id="offer-stage" className="panel-title" ref={stageHeading} tabIndex={-1}>
        {stageTitles[step.kind]}
      </Typography>
      {step.kind === 'edit' && (
        <OfferForm draft={draft} onChange={onDraftChange} onReview={(offer) => move({ kind: 'review', offer })} />
      )}
      {step.kind === 'review' && (
        <>
          <p className="panel-description">Confirma estos datos para compararlos con tu último perfil confirmado.</p>
          <OfferDetails offer={step.offer} />
          {pending && (
            <p className="inline-progress" role="status">
              <CircularProgress size={17} aria-hidden="true" /> Analizando la oferta…
            </p>
          )}
          {error && (
            <Alert severity="error" className="form-alert">
              {error.status === 503 ? 'El análisis no está disponible en este momento. Tu oferta sigue aquí.' : error.message}
            </Alert>
          )}
          <div className="form-actions with-back">
            <Button disabled={pending} startIcon={<ArrowBackRounded />} onClick={() => move({ kind: 'edit' })}>
              Volver a editar
            </Button>
            {error?.status === 404 ? (
              <Button component={Link} to="/perfil" variant="contained">Ir a Mi perfil</Button>
            ) : (
              <Button
                variant="contained"
                endIcon={<ArrowForwardRounded />}
                disabled={pending}
                onClick={() => void analyze(step.offer)}
              >
                {error?.status === 503 ? 'Volver a intentar' : 'Analizar oferta'}
              </Button>
            )}
          </div>
        </>
      )}
      {step.kind === 'result' && (
        <>
          <OfferResult analysis={step.analysis} />
          <div className="form-actions offer-result-actions">
            <Button variant="outlined" startIcon={<ArrowBackRounded />} onClick={() => move({ kind: 'edit' })}>
              Editar oferta
            </Button>
          </div>
        </>
      )}
    </section>
  );
}

export function OfferAnalysisPage(props: OfferPageProps) {
  const { confirmed, draft, hasDraftChanges } = useProfileSession();
  const confirmedSkills = confirmed?.profile.habilidades ?? [];
  const confirmedKeys = new Set(confirmedSkills.map(skillKey));
  const pendingSkills = hasDraftChanges
    ? uniqueSkills(splitEntries(draft.skills)).filter((skill) => !confirmedKeys.has(skillKey(skill)))
    : [];

  return (
    <div className="site-container workspace">
      <div className="workspace-intro">
        <Typography variant="h1">Analizar una oferta</Typography>
        <p>Pega una oferta laboral externa y compárala con tu perfil confirmado.</p>
      </div>
      {confirmed && hasDraftChanges && (
        <Alert severity="info" className="ranking-alert">
          El análisis usa tu perfil confirmado. Los cambios del borrador se aplican cuando confirmas de nuevo.{' '}
          <Link to="/perfil">Revisar y confirmar cambios</Link>
          {pendingSkills.length > 0 && <p className="draft-skill-note">Habilidades pendientes de confirmar · {pendingSkills.join(', ')}</p>}
        </Alert>
      )}
      {confirmed ? (
        <div className="workspace-grid">
          <ConfirmedOfferAnalysis
            key={`${confirmed.reference.perfil_id}:${confirmed.reference.version_perfil}`}
            {...props}
            reference={confirmed.reference}
          />
          <aside className="surface profile-aside" aria-labelledby="offer-profile-title">
            <span className="feature-icon"><FactCheckOutlined /></span>
            <Typography variant="h3" component="h2" id="offer-profile-title">Perfil confirmado</Typography>
            {confirmed.profile.cargo_objetivo && <p>{confirmed.profile.cargo_objetivo}</p>}
            <details className="requirements">
              <summary>Habilidades usadas en el análisis <ExpandMoreRounded /></summary>
              <ul className="confirmed-skills">
                {confirmedSkills.map((skill) => <li key={skillKey(skill)}>{skill}</li>)}
              </ul>
            </details>
          </aside>
        </div>
      ) : (
        <section className="surface empty-state">
          <span className="feature-icon"><FactCheckOutlined /></span>
          <Typography variant="h3" component="h2">Confirma tu perfil para continuar</Typography>
          <p>Necesitas una versión confirmada de tu perfil para compararla con una oferta.</p>
          <Button component={Link} to="/perfil" variant="contained" endIcon={<ArrowForwardRounded />}>
            Ir a Mi perfil
          </Button>
        </section>
      )}
    </div>
  );
}
