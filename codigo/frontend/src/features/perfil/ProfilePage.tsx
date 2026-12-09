import ArrowBackRounded from '@mui/icons-material/ArrowBackRounded';
import ArrowForwardRounded from '@mui/icons-material/ArrowForwardRounded';
import CheckRounded from '@mui/icons-material/CheckRounded';
import EditNoteRounded from '@mui/icons-material/EditNoteRounded';
import {
  Alert, Button, CircularProgress, FormControl, FormControlLabel, FormHelperText,
  FormLabel, Radio, RadioGroup, TextField, Typography,
} from '@mui/material';
import { useEffect, useRef, useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router';
import type { ReviewedProfile } from '../../shared/api/profiles';
import { CvUpload } from './CvUpload';
import { StartConversation } from '../asistente/StartConversation';
import { reviewDraft, type DraftErrors } from './profileDraft';
import { ProfileReview } from './ProfileReview';
import { useProfileSession } from './ProfileSession';
import { SkillEditor } from './SkillEditor';

export function ProfilePage() {
  const {
    draft, updateDraft, applyExtraction, toggleSuggestedSkill, removeSkill, confirmed, hasDraftChanges,
    result, academicResult, confirmDraft,
  } = useProfileSession();
  const [review, setReview] = useState<ReviewedProfile | null>(null);
  const [errors, setErrors] = useState<DraftErrors>({});
  const [uploadBusy, setUploadBusy] = useState(false);
  const mounted = useRef(false);
  const focusStage = useRef(false);
  const stageHeading = useRef<HTMLHeadingElement>(null);
  const navigate = useNavigate();
  const pending = result.kind === 'loading' || academicResult?.kind === 'loading';
  const profileError = result.kind === 'error' && result.source === 'profile' ? result : null;
  const needsNewProfile = profileError?.error.status === 404 || profileError?.error.status === 409;
  const error = profileError?.error;
  const editingDisabled = pending || uploadBusy;
  const cv = draft.origin.kind === 'pdf' ? draft.origin : null;

  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);

  useEffect(() => {
    if (focusStage.current) stageHeading.current?.focus();
  }, [review]);

  function next(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (editingDisabled) return;
    const result = reviewDraft(draft);

    if ('errors' in result) {
      setErrors(result.errors);
      const firstField = Object.keys(result.errors)[0];
      event.currentTarget.querySelector<HTMLElement>(`[name="${firstField}"]`)?.focus();
      return;
    }

    focusStage.current = true;
    setErrors({});
    setReview(result.profile);
  }

  async function showRecommendations() {
    if (review && await confirmDraft(review, needsNewProfile) && mounted.current) {
      navigate('/recomendaciones');
    }
  }

  return (
    <div className="site-container workspace">
      <div className="workspace-intro">
        <Typography variant="h1">Mi perfil</Typography>
        <p>Cuéntanos qué sabes hacer y qué tipo de trabajo te interesa.</p>
        {confirmed && <StartConversation label="Conversar sobre mi perfil confirmado"
          profile={{ ...confirmed.profile, ...confirmed.reference }} method={result.method} disabled={pending} />}
      </div>
      <div className="workspace-grid">
        <section className="surface profile-surface" aria-labelledby="profile-stage">
          <Typography variant="h2" id="profile-stage" className="panel-title" ref={stageHeading} tabIndex={-1}>
            {review ? 'Revisa tu perfil' : 'Tu perfil profesional'}
          </Typography>
          {review ? (
            <>
              <p className="panel-description" role="status">
                {confirmed && !hasDraftChanges
                  ? 'Estás revisando tu perfil confirmado.'
                  : 'Al confirmar este borrador, estas habilidades se usarán para revisar ofertas y buscar oportunidades.'}
              </p>
              <ProfileReview profile={review} draft={draft} />
              {error && (
                <Alert severity="error" className="form-alert">
                  {error.status === 503 ? 'No pudimos buscar oportunidades. Tu borrador sigue aquí.' : error.message}
                </Alert>
              )}
              {pending && (
                <p className="inline-progress" role="status">
                  <CircularProgress size={17} aria-hidden="true" />
                  Buscando oportunidades…
                </p>
              )}
              <div className="form-actions with-back">
                <Button disabled={pending} startIcon={<ArrowBackRounded />} onClick={() => setReview(null)}>
                  Volver a editar
                </Button>
                <Button
                  disabled={pending}
                  variant="contained"
                  endIcon={<ArrowForwardRounded />}
                  onClick={() => void showRecommendations()}
                >
                  {needsNewProfile ? 'Confirmar como perfil nuevo' : confirmed && !hasDraftChanges
                    ? 'Descubrir oportunidades' : 'Confirmar perfil y ver oportunidades'}
                </Button>
              </div>
            </>
          ) : (
            <>
              <CvUpload
                activeFile={cv?.fileName}
                busy={uploadBusy}
                disabled={pending}
                onBusyChange={setUploadBusy}
                onExtracted={(profile, fileName) => {
                  applyExtraction(profile, fileName);
                  setErrors({});
                }}
              />
              <form className="profile-form" noValidate onSubmit={next}>
                {hasDraftChanges && (
                  <Alert severity="info">Tus cambios son un borrador. Revísalos y confírmalos para usar el perfil actualizado.</Alert>
                )}
                <SkillEditor
                  key={cv?.extractionId}
                  disabled={editingDisabled}
                  value={draft.skills}
                  confirmedSkills={confirmed?.profile.habilidades}
                  error={errors.skills}
                  suggestions={cv?.suggestions}
                  onChange={(value) => {
                    updateDraft('skills', value);
                    setErrors((previous) => ({ ...previous, skills: undefined }));
                  }}
                  onToggle={(skill) => {
                    toggleSuggestedSkill(skill);
                    setErrors((previous) => ({ ...previous, skills: undefined }));
                  }}
                  onRemove={removeSkill}
                />
                <div className="field-pair">
                  <TextField
                    name="role"
                    label="Cargo de interés"
                    fullWidth
                    disabled={editingDisabled}
                    placeholder="Ej. Analista de datos"
                    value={draft.role}
                    onChange={(event) => updateDraft('role', event.target.value)}
                  />
                  <TextField
                    name="experience"
                    label="Experiencia en meses"
                    type="number"
                    fullWidth
                    disabled={editingDisabled}
                    value={draft.experience}
                    slotProps={{ htmlInput: { min: 0, step: 1 } }}
                    error={Boolean(errors.experience)}
                    helperText={errors.experience ?? 'Opcional. Deja vacío si no la conoces.'}
                    onChange={(event) => {
                      updateDraft('experience', event.target.value);
                      setErrors((previous) => ({ ...previous, experience: undefined }));
                    }}
                  />
                </div>
                <TextField
                  name="description"
                  label="Resumen profesional breve"
                  fullWidth
                  multiline
                  minRows={3}
                  maxRows={8}
                  disabled={editingDisabled}
                  placeholder="Resume tu experiencia o tus intereses profesionales."
                  value={draft.description}
                  error={Boolean(errors.description)}
                  helperText={
                    <>
                      {errors.description ?? 'Síntesis editable y opcional, separada del texto completo del CV.'}
                      {' · '}{[...draft.description].length}/500 caracteres
                    </>
                  }
                  onChange={(event) => {
                    updateDraft('description', event.target.value);
                    setErrors((previous) => ({ ...previous, description: undefined }));
                  }}
                />
                <details className="profile-optional" key={draft.origin.kind} open={Boolean(cv) || undefined}>
                  <summary>Formación, trayectoria y preferencias</summary>
                  <div className="profile-optional-fields">
                    <TextField
                      label="Formación"
                      fullWidth
                      multiline
                      minRows={2}
                      maxRows={9}
                      value={draft.education}
                      disabled={editingDisabled}
                      onChange={(event) => updateDraft('education', event.target.value)}
                    />
                    <TextField
                      label="Trayectoria profesional"
                      fullWidth
                      multiline
                      minRows={2}
                      maxRows={9}
                      value={draft.experienceText}
                      disabled={editingDisabled}
                      onChange={(event) => updateDraft('experienceText', event.target.value)}
                    />
                    <TextField
                      label="Ubicaciones preferidas"
                      fullWidth
                      value={draft.locations}
                      disabled={editingDisabled}
                      helperText="Separa las ubicaciones por comas."
                      onChange={(event) => updateDraft('locations', event.target.value)}
                    />
                    <TextField
                      label="Modalidades preferidas"
                      fullWidth
                      value={draft.modalities}
                      disabled={editingDisabled}
                      helperText="Usa remoto, presencial, híbrido o no especificado. Separa por comas."
                      onChange={(event) => updateDraft('modalities', event.target.value)}
                    />
                  </div>
                </details>
                <FormControl component="fieldset" disabled={editingDisabled} error={Boolean(errors.dataType)}>
                  <FormLabel component="legend" id="profile-data-label">¿Qué datos estás usando?</FormLabel>
                  <RadioGroup
                    row
                    name="dataType"
                    aria-labelledby="profile-data-label"
                    aria-describedby={errors.dataType ? 'profile-data-error' : undefined}
                    aria-required="true"
                    value={draft.dataType}
                    onChange={(_, value) => {
                      if (value !== 'real' && value !== 'ficticio') return;
                      updateDraft('dataType', value);
                      setErrors((previous) => ({ ...previous, dataType: undefined }));
                    }}
                  >
                    <FormControlLabel value="ficticio" control={<Radio />} label="De ejemplo" />
                    <FormControlLabel value="real" control={<Radio />} label="De mi perfil real" />
                  </RadioGroup>
                  {errors.dataType && <FormHelperText id="profile-data-error">{errors.dataType}</FormHelperText>}
                </FormControl>
                <div className="form-actions">
                  <Button type="submit" variant="contained" disabled={editingDisabled} endIcon={<ArrowForwardRounded />}>
                    Revisar perfil
                  </Button>
                </div>
              </form>
            </>
          )}
        </section>
        <aside className="surface profile-aside" aria-labelledby="journey-title">
          <span className="feature-icon"><EditNoteRounded /></span>
          <Typography variant="h3" component="h2" id="journey-title">Tu recorrido</Typography>
          <ol className="journey-list">
            <li aria-current={!review ? 'step' : undefined}>
              <span aria-hidden="true">{review ? <CheckRounded fontSize="inherit" /> : '1'}</span> Completa tu perfil
            </li>
            <li aria-current={review ? 'step' : undefined}><span aria-hidden="true">2</span> Revisa tus datos</li>
            <li><span aria-hidden="true">3</span> Explora recomendaciones</li>
          </ol>
          <p>{confirmed ? 'Las oportunidades y el análisis de ofertas usan tu último perfil confirmado.' : (
            'Puedes editar tu perfil después de explorar las recomendaciones.'
          )}</p>
        </aside>
      </div>
    </div>
  );
}
