import ArrowForwardRounded from '@mui/icons-material/ArrowForwardRounded';
import EditOutlined from '@mui/icons-material/EditOutlined';
import ExpandMoreRounded from '@mui/icons-material/ExpandMoreRounded';
import ExploreOutlined from '@mui/icons-material/ExploreOutlined';
import { Alert, Button, Chip, CircularProgress, Typography } from '@mui/material';
import { useState } from 'react';
import { Link } from 'react-router';
import { AssistantPanel } from '../asistente/AssistantPanel';
import { StartConversation } from '../asistente/StartConversation';
import { InterviewSetup } from '../entrevistas/InterviewSetup';
import { DEFAULT_METHOD, METHODS, type Recommendation, type RecommendationMethod } from '../../shared/api/recommendations';
import { RequirementList } from '../../shared/ui/RequirementBreakdown';
import { SimilarityScore } from '../../shared/ui/SimilarityScore';
import { TechnicalDetails } from '../../shared/ui/TechnicalDetails';
import { useProfileSession } from '../perfil/ProfileSession';
import type { ProfileReference, ReviewedProfile } from '../../shared/api/profiles';
import { MethodPicker } from './MethodPicker';

const modalities = { remoto: 'Remoto', presencial: 'Presencial', hibrido: 'Híbrido', no_especificado: '' };

function RecommendationCard({ item, method, academic, profile, onAssistant, onInterview }: {
  item: Recommendation; method: RecommendationMethod; academic: boolean;
  profile: ReviewedProfile & ProfileReference;
  onAssistant: () => void; onInterview: () => void;
}) {
  const months = item.experiencia_minima_meses;
  const description = [
    item.ubicacion, modalities[item.modalidad],
    months === null ? null : months === 0 ? 'Sin experiencia mínima' : `Desde ${months} ${months === 1 ? 'mes' : 'meses'} de experiencia`,
  ].filter(Boolean).join(' · ');
  const score = (
    <SimilarityScore
      label={method === DEFAULT_METHOD ? 'Similitud textual' : 'Similitud semántica'}
      score={item.puntaje_similitud}
    />
  );


  return (
    <article className="surface recommendation-card">
      <Typography component="h2" variant="h3">{item.cargo}</Typography>
      <div className="recommendation-card-top">
        {academic && <span className="ranking-position" aria-label={`Posición ${item.posicion}`}>{item.posicion}</span>}
        <Chip
          label={item.tipo_dato === 'ficticio' ? 'Datos ficticios' : 'Vigencia sin confirmar'}
          variant="outlined"
          size="small"
        />
      </div>
      <p className="recommendation-meta">{description || 'El catálogo ofrece pocos datos sobre esta oportunidad.'}</p>
      {academic && score}
      <div className="opportunity-requirements">
        <Typography component="h3" sx={{ fontWeight: 650 }}>Requisitos</Typography>
        <RequirementList
          checks={item.comprobaciones_requisitos}
          emptyMessage="El catálogo no indica requisitos que podamos comprobar."
        />
      </div>
      {!academic && <TechnicalDetails>{score}<p>Posición en el ranking: {item.posicion}</p></TechnicalDetails>}
      <div className="form-actions">
        <Button variant="outlined" onClick={onAssistant}>Consultar vacante</Button>
        <StartConversation label="Conversar sobre esta vacante" profile={profile} vacancy={item} method={method} />
        <Button variant="contained" onClick={onInterview}>Practicar entrevista</Button>
      </div>
    </article>
  );
}

export function RecommendationsPage({ academic = false }: { academic?: boolean }) {
  const [selection, setSelection] = useState<{
    executionId: string; vacancyId: string; version: number; action: 'assistant' | 'interview';
  } | null>(null);
  const { confirmed, hasDraftChanges, result: standardResult, academicResult, changeMethod } = useProfileSession();
  const result = academic && academicResult ? academicResult : standardResult;
  const ranking = result.kind === 'ready' ? result.ranking : null;
  const pending = result.kind === 'loading';
  const failure = result.kind === 'error' ? result : null;
  const canChangeMethod = academic && confirmed != null;
  const busy = standardResult.kind === 'loading' || academicResult?.kind === 'loading';
  const needsNewProfile = failure?.error.status === 404 || failure?.error.status === 409;
  const results = ranking?.resultados.slice(0, 5) ?? [];
  const selectedVacancy = selection?.executionId === ranking?.ejecucion_id
    ? results.find((item) => item.vacante_id === selection?.vacancyId && item.version_vacante === selection?.version)
    : undefined;
  const hasRealRecords = results.some((item) => item.tipo_dato === 'real');

  return (
    <div className="site-container workspace recommendations">
      <div className="workspace-intro recommendations-intro">
        <div>
          <Typography variant="h1">{academic ? 'Espacio académico' : 'Oportunidades para mí'}</Typography>
          <p>{academic
            ? 'Compara los recomendadores usando la misma versión del perfil confirmado.'
            : 'Explora oportunidades del catálogo y revisa qué requisitos aparecen en tu perfil.'}</p>
        </div>
        {confirmed && (
          <Button component={Link} to="/perfil" variant="outlined" startIcon={<EditOutlined />}>
            Editar mi perfil
          </Button>
        )}
      </div>
      {canChangeMethod && (
        <div className="surface methods-panel">
          <MethodPicker value={result.method} onChange={(method) => void changeMethod(method)} disabled={busy} />
          {!ranking && !failure && !pending && (
            <Button onClick={() => void changeMethod(result.method)} disabled={busy}>Ejecutar recomendación</Button>
          )}
        </div>
      )}
      {pending && (
        <p className="inline-progress" role="status">
          <CircularProgress size={17} aria-hidden="true" />
          {academic ? `Buscando recomendaciones con ${METHODS[result.method].label}…` : 'Buscando oportunidades…'}
        </p>
      )}
      {failure && (
        <>
          <Alert severity="error" className="ranking-alert">
            {!academic && failure.error.status === 503 ? 'No pudimos buscar oportunidades en este momento.' : failure.error.message}
          </Alert>
          <div className="ranking-error-actions">
            {canChangeMethod && !needsNewProfile ? (
              <>
                {failure.error.status === 503 && failure.method !== DEFAULT_METHOD && (
                  <Button variant="contained" disabled={busy} onClick={() => void changeMethod(DEFAULT_METHOD)}>Probar con TF-IDF</Button>
                )}
                <Button variant="outlined" disabled={busy} onClick={() => void changeMethod(failure.method)}>Volver a intentar</Button>
              </>
            ) : (
              <Button variant="contained" component={Link} to="/perfil">Revisar mi perfil</Button>
            )}
          </div>
        </>
      )}
      {ranking && (
        <>
          <div className="ranking-bar">
            <span role="status">
              {results.length} {results.length === 1 ? 'oportunidad' : 'oportunidades'}
              {academic && ` · Perfil versión ${ranking.version_perfil}`}
            </span>
            {academic && (
              <Chip label={METHODS[ranking.metodo].label} size="small" color="primary" variant="outlined" />
            )}
          </div>
          {academic && (
            <div className="surface recommendation-method-details">
              <p><strong>{METHODS[ranking.metodo].label}.</strong> {METHODS[ranking.metodo].description}</p>
              <p>Modelo · {ranking.version_modelo}</p>
            </div>
          )}
        </>
      )}
      {hasDraftChanges && ranking && (
        <Alert severity="info" className="ranking-alert">
          Estas oportunidades usan tu perfil confirmado.{' '}
          <Link to="/perfil">Revisa y confirma los cambios del borrador</Link> para actualizarlas.
        </Alert>
      )}
      {hasRealRecords && (
        <Alert severity="info" className="ranking-alert">
          El catálogo puede incluir vacantes históricas. Verifica su vigencia antes de postularte.
        </Alert>
      )}
      {ranking && confirmed && results.length ? (
        <>
          {results.some((item) => item.comprobaciones_requisitos.some((check) => check.estado === 'sin_evidencia')) && (
            <p className="evidence-note">Sin evidencia indica que faltan datos en tu perfil confirmado para comprobar ese requisito.</p>
          )}
          <div className="recommendations-grid" key={ranking.ejecucion_id}>
            {results.map((item) => (
              <RecommendationCard
                key={`${item.vacante_id}:${item.version_vacante}`}
                item={item}
                method={ranking.metodo}
                academic={academic}
                profile={{ ...confirmed.profile, ...confirmed.reference }}
                onAssistant={() => setSelection({ executionId: ranking.ejecucion_id,
                  vacancyId: item.vacante_id, version: item.version_vacante, action: 'assistant' })}
                onInterview={() => setSelection({ executionId: ranking.ejecucion_id,
                  vacancyId: item.vacante_id, version: item.version_vacante, action: 'interview' })}
              />
            ))}
          </div>
          {!academic && (
            <details className="requirements surface recommendation-method-details">
              <summary>Cómo se generaron estas oportunidades <ExpandMoreRounded /></summary>
              <p>{METHODS[ranking.metodo].description}</p>
              <p>Método: {METHODS[ranking.metodo].label}. Modelo: {ranking.version_modelo}</p>
              <p>Versión del perfil: {ranking.version_perfil}</p>
            </details>
          )}
        </>
      ) : !pending && !failure && (
        <section className="surface empty-state">
          <span className="feature-icon"><ExploreOutlined /></span>
          <Typography variant="h3" component="h2">
            {ranking ? 'No encontramos recomendaciones' : 'Tus recomendaciones empiezan con tu perfil'}
          </Typography>
          <p>{ranking ? 'Puedes revisar tus datos y volver a buscar.' : 'Agrega tus habilidades y revisa tu perfil para consultar el catálogo.'}</p>
          <Button component={Link} to="/perfil" variant="contained" endIcon={<ArrowForwardRounded />}>
            {ranking ? 'Revisar mi perfil' : 'Ir a mi perfil'}
          </Button>
        </section>
      )}
      {ranking && selectedVacancy && confirmed && (
        selection?.action === 'assistant'
          ? <AssistantPanel key={`${ranking.ejecucion_id}:${selectedVacancy.vacante_id}:assistant`}
              profile={{ ...confirmed.profile, ...confirmed.reference }}
              vacancy={selectedVacancy} method={ranking.metodo} />
          : <InterviewSetup key={`${ranking.ejecucion_id}:${selectedVacancy.vacante_id}:interview`}
              profile={{ ...confirmed.profile, ...confirmed.reference }}
              vacancy={selectedVacancy} method={ranking.metodo} />
      )}
    </div>
  );
}
