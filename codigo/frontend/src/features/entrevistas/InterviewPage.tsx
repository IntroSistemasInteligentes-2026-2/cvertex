import { Alert, Button, CircularProgress, TextField, Typography } from '@mui/material';
import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router';
import { ApiError } from '../../shared/api/client';
import { deleteInterview, evaluateInterview, getInterview, saveTextAnswers, type Criterion, type InterviewView } from '../../shared/api/interviews';
import { VoiceAnswer } from './VoiceAnswer';
import { StartConversation } from '../asistente/StartConversation';
import { useQuestionSpeech } from './useQuestionSpeech';

const criteria: { key: Criterion; label: string }[] = [
  { key: 'pertinencia', label: 'Pertinencia' }, { key: 'cobertura', label: 'Cobertura' },
  { key: 'razonamiento', label: 'Razonamiento' }, { key: 'claridad', label: 'Claridad' },
];

export function InterviewPage() {
  const { entrevistaId } = useParams();
  const id = entrevistaId ?? '';
  const navigate = useNavigate();
  const [view, setView] = useState<InterviewView | null>(null);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<'saving' | 'evaluating' | 'retrying' | 'refreshing' | null>(null);
  const [voiceBusy, setVoiceBusy] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const busyRef = useRef(false);
  const idRef = useRef(id);
  const speech = useQuestionSpeech();
  idRef.current = id;

  function accept(next: InterviewView) {
    if (next.entrevista.entrevista_id !== idRef.current) return;
    setView(next);
    setDrafts((previous) => {
      const updated = { ...previous };
      for (const answer of next.respuestas) updated[answer.pregunta_id] = answer.texto_respuesta;
      return updated;
    });
  }

  useEffect(() => {
    const controller = new AbortController();
    busyRef.current = false;
    speech.stop();
    setView(null);
    setDrafts({});
    setLoading(true);
    setBusy(null);
    setError(null);
    if (!id) { setError('Falta el identificador de entrevista.'); setLoading(false); return; }
    void getInterview(id, controller.signal).then((result) => {
      if (!controller.signal.aborted) accept(result);
    }).catch((failure) => {
      if (!controller.signal.aborted) setError(failure instanceof ApiError ? failure.message : 'No se pudo recuperar la entrevista.');
    }).finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [id]);

  async function run(label: NonNullable<typeof busy>, action: () => Promise<InterviewView>) {
    if (busyRef.current || voiceBusy) return;
    const requestId = id;
    busyRef.current = true;
    setBusy(label);
    setError(null);
    try {
      accept(await action());
    } catch (failure) {
      if (idRef.current === requestId) {
        if (failure instanceof ApiError && failure.status === 410) setView(null);
        setError(failure instanceof ApiError ? failure.message : 'No se pudo completar la operación.');
      }
      // Tras un error de red o una revisión 409, reconciliar con el servidor.
      if (idRef.current === requestId) {
        try { accept(await getInterview(requestId)); } catch { /* El botón de actualizar sigue disponible. */ }
      }
    } finally {
      if (idRef.current === requestId) { busyRef.current = false; setBusy(null); }
    }
  }

  async function remove() {
    if (busyRef.current || voiceBusy || deleting ||
        !window.confirm('¿Eliminar esta entrevista, sus respuestas y transcripciones de CVertex? También se eliminarán sus conversaciones vinculadas.')) return;
    speech.stop();
    setDeleting(true);
    setError(null);
    try { await deleteInterview(id); navigate('/recomendaciones'); }
    catch (failure) { setError(failure instanceof ApiError ? failure.message : 'No se pudo eliminar la entrevista.'); }
    finally { setDeleting(false); }
  }

  if (loading) return <div className="site-container workspace"><p role="status"><CircularProgress size={18} /> Recuperando entrevista…</p></div>;
  if (!view) return <div className="site-container workspace">
    <Alert severity="error">{error ?? 'No se encontró la entrevista.'}</Alert>
    <Button component={Link} to="/recomendaciones">Ir a recomendaciones</Button>
  </div>;

  const interview = view.entrevista;
  const answered = new Set(view.respuestas.map((answer) => answer.pregunta_id));
  const evaluated = new Set(view.evaluaciones.map((evaluation) => evaluation.respuesta_id));
  const pendingAnswers = view.respuestas.filter((answer) => !evaluated.has(answer.respuesta_id));
  const unsaved = interview.preguntas.filter((question) => !answered.has(question.pregunta_id) && drafts[question.pregunta_id]?.trim());
  const blocked = busy !== null || voiceBusy || deleting;

  return <div className="site-container workspace recommendations">
    <div className="workspace-intro">
      <Typography component="h1" variant="h1">Entrevista: {view.vacante_cargo}</Typography>
      <p>Estado: {interview.estado} · Perfil {interview.perfil_id}, versión {interview.version_perfil} ·
        Motor: {view.motor === 'reglas' ? 'reglas (demostración)' : 'Qwen3'} · Modalidad: {view.modalidad_respuesta}</p>
      {view.metodo_generacion === 'respaldo_reglas' &&
        <Alert severity="info">Las preguntas se generaron con el método de reglas porque Qwen3 no devolvió una entrevista válida.</Alert>}
      <Button component={Link} to="/recomendaciones">Volver a recomendaciones</Button>
      <StartConversation label="Analizar mi entrevista con el asistente" interviewId={id} disabled={blocked} />
      <Button disabled={blocked} onClick={() => void run('refreshing', () => getInterview(id))}>Actualizar estado</Button>
      <Button color="error" disabled={blocked} onClick={() => void remove()}>Eliminar entrevista</Button>
    </div>
    {error && <Alert severity="error">{error}</Alert>}
    {busy && <p role="status" className="inline-progress"><CircularProgress size={17} />
      {busy === 'saving' ? 'Guardando respuestas…' : busy === 'refreshing' ? 'Actualizando estado…' :
        'Evaluando; Qwen3 puede tardar varios minutos…'}</p>}
    {interview.preguntas.map((question) => {
      const answer = view.respuestas.find((item) => item.pregunta_id === question.pregunta_id);
      const evaluation = view.evaluaciones.find((item) => item.pregunta_id === question.pregunta_id);
      return <section className="surface" key={question.pregunta_id} aria-label={`Pregunta ${question.orden}`}>
        <Typography component="h2" variant="h3">{question.orden}. {question.texto_pregunta}</Typography>
        {speech.supported ? <div className="form-actions">
          <Button variant="outlined" disabled={blocked}
            onClick={() => speech.play(question.pregunta_id, question.texto_pregunta)}>
            {speech.speakingId === question.pregunta_id ? 'Repetir pregunta' : 'Escuchar pregunta'}
          </Button>
          <Button disabled={!speech.speakingId} onClick={speech.stop}>Detener voz</Button>
        </div> : <p><small>La lectura de voz no está disponible en este navegador.</small></p>}
        <p><small>Requisito evaluado: {question.requisito_evaluado}</small></p>
        {view.modalidad_respuesta === 'voz' ? <VoiceAnswer
          interviewId={id} questionId={question.pregunta_id} view={view} onView={accept}
          busyElsewhere={blocked} onBusyChange={setVoiceBusy} onBeforeRecording={speech.stop} /> : <TextField
            label={`Respuesta a la pregunta ${question.orden}`} fullWidth multiline minRows={3}
            value={drafts[question.pregunta_id] ?? ''} slotProps={{ htmlInput: { maxLength: 10000 } }}
            disabled={blocked || interview.estado === 'finalizada' || Boolean(answer)}
            onChange={(event) => setDrafts((previous) => ({ ...previous, [question.pregunta_id]: event.target.value }))} />}
        {answer && <p>Respuesta registrada ({answer.origen_respuesta}).</p>}
        {!answer && <p><small>Pendiente de respuesta confirmada.</small></p>}
        {answer && !evaluation && <Alert severity="info">Evaluación pendiente; no hay puntaje para esta respuesta.</Alert>}
        {evaluation && <div className="resultado">
          <Typography component="h3" variant="h3">Retroalimentación</Typography>
          <p>{criteria.map(({ key, label }) => `${label}: ${evaluation.puntajes[key]}/2`).join(' · ')}</p>
          <p>Fortalezas: {evaluation.fortalezas.join('; ') || 'Sin fortalezas registradas'}</p>
          <p>Omisiones: {evaluation.omisiones.join('; ') || 'Sin omisiones registradas'}</p>
          <p>Sugerencia: {evaluation.sugerencia_mejora}</p>
        </div>}
      </section>;
    })}
    <section className="surface">
      {view.modalidad_respuesta === 'texto' && interview.estado !== 'finalizada' &&
        <Button variant="outlined" disabled={blocked || unsaved.length === 0}
          onClick={() => void run('saving', () => saveTextAnswers(id, unsaved.map((question) => ({
            pregunta_id: question.pregunta_id, texto_respuesta: drafts[question.pregunta_id].trim(),
          }))))}>Guardar respuestas escritas</Button>}
      <Button variant="contained" disabled={blocked || interview.estado === 'finalizada' || view.respuestas.length === 0 || unsaved.length > 0}
        onClick={() => void run('evaluating', () => evaluateInterview(id))}>Evaluar respuestas registradas</Button>
      {unsaved.length > 0 && <p>Guarda tus respuestas escritas antes de evaluar.</p>}
      {pendingAnswers.length > 0 && view.resumen && interview.estado !== 'finalizada' &&
        <Button variant="outlined" disabled={blocked} onClick={() => void run('retrying', () => evaluateInterview(id, true))}>
          Reintentar evaluaciones pendientes
        </Button>}
    </section>
    {view.resumen && <section className="surface" aria-label="Resumen de entrevista">
      <Typography component="h2" variant="h3">Resumen general</Typography>
      <p>{view.resumen.respuestas_evaluadas} de {interview.preguntas.length} preguntas evaluadas.</p>
      <p>{criteria.map(({ key, label }) => `${label}: ${view.resumen?.promedio_por_criterio[key]?.toFixed(2) ?? 'pendiente'}/2`).join(' · ')}</p>
      <p>Fortalezas: {view.resumen.fortalezas.join('; ') || 'Sin datos'}</p>
      <p>Acciones de mejora: {view.resumen.acciones_mejora.join('; ') || 'Sin datos'}</p>
    </section>}
  </div>;
}
