import { Alert, Button, CircularProgress, FormControl, InputLabel, MenuItem, Select, Typography } from '@mui/material';
import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router';
import { ApiError } from '../../shared/api/client';
import { createInterview, type AnswerMode, type InterviewEngine } from '../../shared/api/interviews';
import type { ProfileReference, ReviewedProfile } from '../../shared/api/profiles';
import type { Recommendation, RecommendationMethod } from '../../shared/api/recommendations';

interface Props {
  profile: ReviewedProfile & ProfileReference;
  vacancy: Recommendation;
  method: RecommendationMethod;
}

export function InterviewSetup({ profile, vacancy, method }: Props) {
  const [count, setCount] = useState(3);
  const [engine, setEngine] = useState<InterviewEngine>('reglas');
  const [mode, setMode] = useState<AnswerMode>('texto');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const current = useRef<AbortController | null>(null);
  const navigate = useNavigate();
  useEffect(() => () => current.current?.abort(), []);

  async function start() {
    if (current.current) return;
    const controller = new AbortController();
    current.current = controller;
    setError(null);
    setBusy(true);
    try {
      const result = await createInterview(profile, vacancy, method, count, engine, mode, controller.signal);
      if (!controller.signal.aborted) navigate(`/entrevistas/${encodeURIComponent(result.entrevista.entrevista_id)}`);
    } catch (failure) {
      if (!controller.signal.aborted) setError(failure instanceof ApiError ? failure.message : 'No se pudo crear la entrevista.');
    } finally {
      if (current.current === controller) current.current = null;
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  return (
    <section className="surface" aria-label={`Entrevista para ${vacancy.cargo}`}>
      <Typography component="h2" variant="h3">Practicar entrevista: {vacancy.cargo}</Typography>
      <p>Usaremos la versión {profile.version_perfil} del perfil y el método {method} que produjo esta vacante.</p>
      <div className="interview-options">
        <FormControl fullWidth><InputLabel id="questions-label">Preguntas</InputLabel>
          <Select labelId="questions-label" label="Preguntas" value={count} disabled={busy}
            onChange={(event) => setCount(Number(event.target.value))}>
            {[3, 4, 5].map((n) => <MenuItem key={n} value={n}>{n}</MenuItem>)}
          </Select></FormControl>
        <FormControl fullWidth><InputLabel id="engine-label">Motor</InputLabel>
          <Select labelId="engine-label" label="Motor" value={engine} disabled={busy}
            onChange={(event) => setEngine(event.target.value as InterviewEngine)}>
            <MenuItem value="llm">Qwen3</MenuItem><MenuItem value="reglas">Reglas (demostración)</MenuItem>
          </Select></FormControl>
        <FormControl fullWidth><InputLabel id="mode-label">Respuesta</InputLabel>
          <Select labelId="mode-label" label="Respuesta" value={mode} disabled={busy}
            onChange={(event) => setMode(event.target.value as AnswerMode)}>
            <MenuItem value="texto">Texto</MenuItem><MenuItem value="voz">Voz</MenuItem>
          </Select></FormControl>
      </div>
      <Button variant="contained" disabled={busy} onClick={() => void start()}>Generar preguntas</Button>
      {busy && <p role="status" className="inline-progress"><CircularProgress size={17} />
        {engine === 'llm' ? 'Qwen3 está generando preguntas; puede tardar varios minutos…' : 'Generando preguntas con reglas…'}</p>}
      {error && <Alert severity="error">{error}</Alert>}
    </section>
  );
}
