import CheckRounded from '@mui/icons-material/CheckRounded';
import AddRounded from '@mui/icons-material/AddRounded';
import { Button, Chip, TextField, Typography } from '@mui/material';
import { useId, useState } from 'react';
import { skillKey, splitEntries, uniqueSkills } from './profileDraft';

const PAGE_SIZE = 8;

interface SkillEditorProps {
  value: string;
  onChange: (value: string) => void;
  confirmedSkills?: string[];
  suggestions?: string[];
  onToggle: (skill: string) => void;
  onRemove: (skill: string) => void;
  disabled: boolean;
  error?: string;
}

export function SkillEditor({ value, onChange, confirmedSkills, suggestions, onToggle, onRemove, disabled, error }: SkillEditorProps) {
  const [query, setQuery] = useState('');
  const [visible, setVisible] = useState(PAGE_SIZE);
  const suggestionsId = useId();
  const entries = splitEntries(value);
  const skills = uniqueSkills(entries);
  const selection = new Set(skills.map(skillKey));
  const confirmed = new Set(confirmedSkills?.map(skillKey));
  const groups = [
    { label: 'En tu perfil confirmado', values: skills.filter((skill) => confirmed.has(skillKey(skill))) },
    { label: 'Por confirmar', values: skills.filter((skill) => !confirmed.has(skillKey(skill))) },
  ];
  const matches = suggestions?.filter((skill) => skillKey(skill).includes(skillKey(query))) ?? [];

  return (
    <div className="skill-editor">
      <TextField
        name="skills"
        label="Habilidades"
        required
        fullWidth
        multiline
        minRows={2}
        maxRows={5}
        disabled={disabled}
        placeholder="Ej. Python, SQL, análisis de datos"
        value={value}
        error={Boolean(error)}
        helperText={error ?? 'Añade habilidades manualmente. Usa comas o una línea por habilidad.'}
        onChange={(event) => onChange(event.target.value)}
        onBlur={() => {
          if (entries.length !== skills.length) onChange(skills.join('\n'));
        }}
      />
      {groups.filter(({ values }) => values.length > 0).map(({ label, values }) => (
        <div key={label} className="skill-selection">
          <Typography component="p">{label}</Typography>
          <ul className="chip-list" aria-label={label}>
            {values.map((skill) => (
              <li key={skillKey(skill)}>
                <Chip
                  label={skill}
                  aria-label={disabled ? undefined : 'Quitar ' + skill}
                  onDelete={disabled ? undefined : () => onRemove(skill)}
                  variant={confirmed.has(skillKey(skill)) ? 'filled' : 'outlined'}
                  size="small"
                />
              </li>
            ))}
          </ul>
        </div>
      ))}
      {suggestions && (
        <section className="skill-suggestions" aria-labelledby={suggestionsId}>
          <Typography component="h3" variant="h3" id={suggestionsId}>Habilidades sugeridas por el CV</Typography>
          {suggestions.length ? (
            <>
              <p>Selecciona las que correspondan a tu perfil. Vuelve a pulsarlas para quitarlas.</p>
              <TextField
                label="Buscar habilidades sugeridas"
                type="search"
                size="small"
                fullWidth
                disabled={disabled}
                value={query}
                onKeyDown={(event) => { if (event.key === 'Enter') event.preventDefault(); }}
                onChange={(event) => {
                  setQuery(event.target.value);
                  setVisible(PAGE_SIZE);
                }}
              />
              <p role="status">{matches.length} {matches.length === 1 ? 'sugerencia' : 'sugerencias'}</p>
              {matches.length > 0 ? (
                <ul className="skill-options">
                  {matches.slice(0, visible).map((skill) => {
                    const selected = selection.has(skillKey(skill));
                    return (
                      <li key={skillKey(skill)}>
                        <Button
                          variant={selected ? 'contained' : 'outlined'}
                          size="small"
                          disabled={disabled}
                          aria-pressed={selected}
                          startIcon={selected ? <CheckRounded /> : <AddRounded />}
                          onClick={() => onToggle(skill)}
                        >
                          {skill}
                        </Button>
                      </li>
                    );
                  })}
                </ul>
              ) : <p>Prueba con otra búsqueda o añade la habilidad manualmente.</p>}
              {matches.length > visible && (
                <Button size="small" onClick={() => setVisible(visible + PAGE_SIZE)} disabled={disabled}>
                  Mostrar más sugerencias
                </Button>
              )}
            </>
          ) : <p>Puedes escribir tus habilidades en el formulario.</p>}
        </section>
      )}
    </div>
  );
}
