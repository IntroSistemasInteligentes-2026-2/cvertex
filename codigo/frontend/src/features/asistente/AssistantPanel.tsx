import { Alert, Button, CircularProgress, TextField, Typography } from '@mui/material';
import { useEffect, useRef, useState, type FormEvent } from 'react';
import { askAssistant, type AssistantAnswer } from '../../shared/api/assistant';
import { ApiError } from '../../shared/api/client';
import type { ProfileReference, ReviewedProfile } from '../../shared/api/profiles';
import type { Recommendation, RecommendationMethod } from '../../shared/api/recommendations';

interface Props {
  profile: ReviewedProfile & ProfileReference;
  vacancy: Recommendation;
  method: RecommendationMethod;
}

export function AssistantPanel({ profile, vacancy, method }: Props) {
  const [question, setQuestion] = useState('¿Por qué me recomiendas esta vacante?');
  const [answer, setAnswer] = useState<AssistantAnswer | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const current = useRef<AbortController | null>(null);

  useEffect(() => () => current.current?.abort(), []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = question.trim();
    if (!text || current.current) return;
    const controller = new AbortController();
    current.current = controller;
    setAnswer(null);
    setError(null);
    setLoading(true);
    try {
      const result = await askAssistant(profile, vacancy, method, text, controller.signal);
      if (!controller.signal.aborted) setAnswer(result);
    } catch (failure) {
      if (!controller.signal.aborted) setError(failure instanceof ApiError ? failure.message : 'No se pudo completar la consulta.');
    } finally {
      if (current.current === controller) current.current = null;
      if (!controller.signal.aborted) setLoading(false);
    }
  }

  return (
    <section className="surface" aria-label={`Asistente para ${vacancy.cargo}`}>
      <Typography component="h2" variant="h3">Consultar vacante: {vacancy.cargo}</Typography>
      <form onSubmit={(event) => void submit(event)}>
        <TextField label="Tu pregunta" fullWidth multiline minRows={2} value={question} disabled={loading}
          slotProps={{ htmlInput: { maxLength: 500 } }}
          helperText={`${question.length}/500 caracteres`}
          onChange={(event) => setQuestion(event.target.value)} />
        <Button type="submit" variant="contained" disabled={loading || !question.trim()}>
          Consultar a Qwen3
        </Button>
      </form>
      {loading && <p role="status" className="inline-progress"><CircularProgress size={17} /> Consultando a Qwen3; puede tardar varios minutos…</p>}
      {error && <Alert severity="error">{error}</Alert>}
      {answer && (
        <div aria-live="polite">
          {answer.estado === 'informacion_insuficiente' &&
            <Alert severity="info">La información disponible no permite una conclusión completa.</Alert>}
          <p>{answer.respuesta}</p>
          {answer.advertencias.length > 0 && <>
            <Typography component="h3" variant="h3">Advertencias</Typography>
            <ul>{answer.advertencias.map((warning, i) => <li key={i}>{warning}</li>)}</ul>
          </>}
          <Typography component="h3" variant="h3">Fuentes utilizadas</Typography>
          <ul>{answer.evidencias.map((evidence) => (
            <li key={evidence.evidencia_id}>
              {evidence.origen} · {evidence.campo}: {evidence.valor}
              <small> ({evidence.evidencia_id})</small>
            </li>
          ))}</ul>
        </div>
      )}
    </section>
  );
}
