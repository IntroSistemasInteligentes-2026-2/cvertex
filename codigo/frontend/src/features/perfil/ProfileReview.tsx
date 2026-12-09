import ExpandMoreRounded from '@mui/icons-material/ExpandMoreRounded';
import { Accordion, AccordionDetails, AccordionSummary, Chip, Typography } from '@mui/material';
import { useId, type ReactNode } from 'react';
import type { ReviewedProfile } from '../../shared/api/profiles';
import { textExcerpt } from '../../shared/ui/textExcerpt';
import { skillKey, type ExtractableField, type ProfileDraft } from './profileDraft';

function ReviewSection({
  title, open = false, children,
}: { title: string; open?: boolean; children: ReactNode }) {
  const id = useId();
  return (
    <Accordion disableGutters elevation={0} defaultExpanded={open}>
      <AccordionSummary id={`${id}-label`} aria-controls={`${id}-content`} expandIcon={<ExpandMoreRounded />}>
        <Typography component="span" sx={{ fontWeight: 650 }}>{title}</Typography>
      </AccordionSummary>
      <AccordionDetails><dl className="profile-details">{children}</dl></AccordionDetails>
    </Accordion>
  );
}

function ReviewField({
  label, value, source, expandable = false,
}: { label: string; value: string | null; source?: string; expandable?: boolean }) {
  const preview = value && expandable ? textExcerpt(value) : value;
  return (
    <div>
      <dt>{label}{value !== null && source && <span className="profile-field-source">{source}</span>}</dt>
      <dd>
        {preview !== value ? (
          <>
            <p className="review-text-preview">{preview}</p>
            <details className="review-text">
              <summary>Texto completo de {label.toLowerCase()} <ExpandMoreRounded /></summary>
              <div className="review-text-full" role="region" aria-label={label} tabIndex={0}>{value}</div>
            </details>
          </>
        ) : value ?? 'Sin indicar'}
      </dd>
    </div>
  );
}

function SkillGroup({ label, skills }: { label: string; skills: string[] }) {
  if (!skills.length) return null;
  return (
    <div>
      <dt>{label}</dt>
      <dd className="chip-list">
        {skills.map((skill, index) => <Chip key={index} label={skill} size="small" />)}
      </dd>
    </div>
  );
}

export function ProfileReview({ profile, draft }: { profile: ReviewedProfile; draft: ProfileDraft }) {
  const cv = draft.origin.kind === 'pdf' ? draft.origin : null;
  const fromCv = new Set(cv?.selectedSuggestions.map(skillKey));
  const months = profile.experiencia_meses;

  function source(field: ExtractableField) {
    return cv?.extracted[field]?.trim() === draft[field].trim() ? 'Extraído del CV' : 'Declarado';
  }

  return (
    <>
      <p className="profile-review-origin">
        {cv ? <>CV de origen · <strong>{cv.fileName}</strong></> : 'Captura manual'}
        {' · '}{profile.tipo_dato === 'ficticio' ? 'Datos de ejemplo' : 'Datos de mi perfil real'}
      </p>
      <div className="profile-review">
        <ReviewSection title="Resumen profesional" open>
          <ReviewField label="Cargo de interés" value={profile.cargo_objetivo} source={source('role')} />
          <ReviewField label="Resumen profesional breve" value={profile.descripcion_profesional} source={source('description')} />
        </ReviewSection>
        <ReviewSection title="Habilidades" open>
          <SkillGroup label="Declaradas" skills={profile.habilidades.filter((skill) => !fromCv.has(skillKey(skill)))} />
          <SkillGroup label="Añadidas desde el CV" skills={profile.habilidades.filter((skill) => fromCv.has(skillKey(skill)))} />
        </ReviewSection>
        <ReviewSection title="Experiencia laboral">
          <ReviewField
            label="Duración"
            value={months === null ? null : `${months} ${months === 1 ? 'mes' : 'meses'}`}
            source={source('experience')}
          />
          <ReviewField label="Trayectoria profesional" value={profile.experiencia_texto} source={source('experienceText')} expandable />
        </ReviewSection>
        <ReviewSection title="Formación académica">
          <ReviewField label="Formación" value={profile.educacion_texto} source={source('education')} expandable />
        </ReviewSection>
        <ReviewSection title="Preferencias laborales">
          <ReviewField
            label="Ubicaciones preferidas"
            value={profile.ubicaciones_preferidas.join(', ') || null}
            source={source('locations')}
          />
          <ReviewField
            label="Modalidades preferidas"
            value={profile.modalidades_preferidas.join(', ') || null}
            source={source('modalities')}
          />
        </ReviewSection>
      </div>
    </>
  );
}
