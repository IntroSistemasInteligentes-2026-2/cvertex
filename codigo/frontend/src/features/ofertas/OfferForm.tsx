import ArrowForwardRounded from '@mui/icons-material/ArrowForwardRounded';
import { Button, TextField } from '@mui/material';
import { useState, type FormEvent } from 'react';
import type { ExternalOffer } from '../../shared/api/offers';
import { reviewOfferDraft, type OfferDraft, type OfferErrors } from './offerDraft';

interface OfferFormProps {
  draft: OfferDraft;
  onChange: (draft: OfferDraft) => void;
  onReview: (offer: ExternalOffer) => void;
}

export function OfferForm({ draft, onChange, onReview }: OfferFormProps) {
  const [errors, setErrors] = useState<OfferErrors>({});

  function update(field: keyof OfferDraft, value: string) {
    onChange({ ...draft, [field]: value });
    setErrors((previous) => ({ ...previous, [field]: undefined }));
  }

  function review(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const prepared = reviewOfferDraft(draft);
    if ('offer' in prepared) {
      onReview(prepared.offer);
      return;
    }

    setErrors(prepared.errors);
    const first = Object.keys(prepared.errors)[0];
    event.currentTarget.querySelector<HTMLElement>(`[name="${first}"]`)?.focus();
  }

  return (
    <form className="profile-form offer-form" noValidate onSubmit={review}>
      <TextField
        name="title"
        label="Cargo de la oferta"
        placeholder="Ej. Analista de datos"
        required
        fullWidth
        value={draft.title}
        error={Boolean(errors.title)}
        helperText={errors.title}
        onChange={(event) => update('title', event.target.value)}
      />
      <TextField
        name="description"
        label="Descripción de la oferta"
        placeholder="Pega aquí la descripción completa"
        required
        fullWidth
        multiline
        minRows={5}
        maxRows={12}
        value={draft.description}
        error={Boolean(errors.description)}
        helperText={errors.description ?? 'De 40 a 20.000 caracteres.'}
        onChange={(event) => update('description', event.target.value)}
      />
      <TextField
        name="skills"
        label="Habilidades requeridas"
        placeholder="Ej. Python, SQL"
        fullWidth
        multiline
        minRows={2}
        maxRows={6}
        value={draft.skills}
        error={Boolean(errors.skills)}
        helperText={errors.skills ?? 'Opcional. Indica solo las que exija la oferta, separadas por comas o líneas.'}
        onChange={(event) => update('skills', event.target.value)}
      />
      <TextField
        name="months"
        label="Experiencia mínima en meses"
        fullWidth
        value={draft.months}
        slotProps={{ htmlInput: { inputMode: 'numeric' } }}
        error={Boolean(errors.months)}
        helperText={errors.months ?? 'Déjala en blanco si se desconoce. Escribe 0 si la oferta indica que no exige experiencia.'}
        onChange={(event) => update('months', event.target.value)}
      />
      <fieldset className="offer-source" aria-describedby="offer-source-help">
        <legend>Fuente opcional</legend>
        <p id="offer-source-help">La URL es un dato de referencia. La vigencia queda sin verificar.</p>
        <div className="field-pair">
          <TextField
            name="sourceName"
            label="Nombre de la fuente"
            fullWidth
            value={draft.sourceName}
            error={Boolean(errors.sourceName)}
            helperText={errors.sourceName}
            onChange={(event) => update('sourceName', event.target.value)}
          />
          <TextField
            name="sourceUrl"
            label="URL de la fuente"
            type="url"
            fullWidth
            value={draft.sourceUrl}
            error={Boolean(errors.sourceUrl)}
            helperText={errors.sourceUrl}
            onChange={(event) => update('sourceUrl', event.target.value)}
          />
        </div>
      </fieldset>
      <div className="form-actions">
        <Button type="submit" variant="contained" endIcon={<ArrowForwardRounded />}>Revisar oferta</Button>
      </div>
    </form>
  );
}
