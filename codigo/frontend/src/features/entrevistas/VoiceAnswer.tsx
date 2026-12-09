import { Alert, Button, CircularProgress, TextField } from '@mui/material';
import { useEffect, useRef, useState } from 'react';
import { ApiError } from '../../shared/api/client';
import { getInterview, type InterviewView } from '../../shared/api/interviews';
import { AUDIO_EXTENSIONS, MAX_AUDIO_BYTES, MAX_AUDIO_SECONDS, confirmTranscript, uploadAudio } from '../../shared/api/voice';

interface Props {
  interviewId: string;
  questionId: string;
  view: InterviewView;
  onView: (view: InterviewView) => void;
  busyElsewhere: boolean;
  onBusyChange: (busy: boolean) => void;
  onBeforeRecording?: () => void;
}

export function VoiceAnswer({ interviewId, questionId, view, onView, busyElsewhere, onBusyChange, onBeforeRecording }: Props) {
  const recorded = view.respuestas.find((answer) => answer.pregunta_id === questionId);
  const provisional = [...view.transcripciones].reverse().find((entry) =>
    entry.pregunta_id === questionId && entry.transcripcion.estado_confirmacion === 'pendiente');
  const [file, setFile] = useState<File | null>(null);
  const [text, setText] = useState('');
  const [recording, setRecording] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const stream = useRef<MediaStream | null>(null);
  const recorder = useRef<MediaRecorder | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const operation = useRef(false);
  const cancelled = useRef(false);
  const alive = useRef(true);

  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
      if (timer.current) clearTimeout(timer.current);
      if (recorder.current?.state === 'recording') recorder.current.stop();
      stream.current?.getTracks().forEach((track) => track.stop());
      stream.current = null;
      onBusyChange(false);
    };
  }, []);

  useEffect(() => { setText(provisional?.transcripcion.texto_transcrito ?? ''); }, [provisional?.transcripcion.transcripcion_id]);

  function stop() {
    if (timer.current) clearTimeout(timer.current);
    if (recorder.current?.state === 'recording') recorder.current.stop();
  }

  function cancel() {
    cancelled.current = true;
    stop();
    setFile(null);
    setStatus('Grabación cancelada.');
  }

  async function start() {
    if (recording || busy || busyElsewhere) return;
    onBeforeRecording?.();
    setError(null);
    try {
      if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
        throw new Error('Este navegador no permite grabar aquí. Puedes cargar un archivo de audio.');
      }
      const input = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (!alive.current) { input.getTracks().forEach((track) => track.stop()); return; }
      const mime = ['audio/webm', 'audio/ogg'].find((candidate) => MediaRecorder.isTypeSupported(candidate));
      if (!mime) {
        input.getTracks().forEach((track) => track.stop());
        throw new Error('Este navegador no ofrece un formato compatible. Carga un archivo.');
      }
      stream.current = input;
      const chunks: Blob[] = [];
      cancelled.current = false;
      const device = new MediaRecorder(input, { mimeType: mime });
      recorder.current = device;
      device.ondataavailable = (event) => { if (event.data.size) chunks.push(event.data); };
      device.onstop = () => {
        input.getTracks().forEach((track) => track.stop());
        stream.current = null;
        recorder.current = null;
        if (!alive.current) return;
        if (cancelled.current) {
          setRecording(false);
          onBusyChange(false);
          return;
        }
        const extension = mime.includes('webm') ? 'webm' : 'ogg';
        const audio = new File(chunks, `respuesta.${extension}`, { type: mime });
        setFile(audio);
        setRecording(false);
        onBusyChange(false);
        setStatus(audio.size ? 'Grabación lista para transcribir.' : 'La grabación quedó vacía.');
      };
      device.start();
      setRecording(true);
      onBusyChange(true);
      setStatus('Grabando… máximo 60 segundos.');
      timer.current = setTimeout(stop, MAX_AUDIO_SECONDS * 1000);
    } catch (failure) {
      stream.current?.getTracks().forEach((track) => track.stop());
      stream.current = null;
      onBusyChange(false);
      if (alive.current) setError(failure instanceof Error ? failure.message : 'No se pudo iniciar el micrófono.');
    }
  }

  function choose(selected: File | undefined) {
    if (!selected) return;
    const extension = selected.name.split('.').pop()?.toLowerCase() ?? '';
    if (!AUDIO_EXTENSIONS.includes(extension) || selected.size === 0 || selected.size > MAX_AUDIO_BYTES) {
      setFile(null);
      setError('Selecciona WAV, WebM, OGG, MP3 o M4A de hasta 10 MiB, con contenido de audio.');
      return;
    }
    setFile(selected);
    setError(null);
    setStatus('Audio seleccionado, pendiente de transcribir.');
  }

  async function run(action: () => Promise<InterviewView>, label: string) {
    if (operation.current || busyElsewhere) return;
    operation.current = true;
    onBusyChange(true);
    setBusy(true);
    setError(null);
    setStatus(label);
    try {
      onView(await action());
      if (alive.current) setStatus(null);
    } catch (failure) {
      if (alive.current) setError(failure instanceof ApiError ? failure.message : 'No se pudo completar la operación.');
      // Una respuesta de red incierta puede haber terminado en el servidor.
      if (alive.current) {
        try { const current = await getInterview(interviewId); if (alive.current) onView(current); }
        catch { /* El botón de actualizar permite reintentar. */ }
      }
    } finally {
      operation.current = false;
      if (alive.current) { setBusy(false); onBusyChange(false); }
    }
  }

  if (recorded) return <div>
    <p>Respuesta {recorded.origen_respuesta === 'voz' ? 'de voz confirmada' : 'de texto'} registrada.</p>
    <p>{recorded.texto_respuesta}</p>
  </div>;
  if (view.entrevista.estado === 'finalizada') return <p>La entrevista está finalizada.</p>;
  if (provisional) return <div>
    <p role="status">Transcripción provisional; aún no es una respuesta evaluable.</p>
    <TextField label="Revisa y corrige el texto reconocido" multiline minRows={3} fullWidth
      value={text} disabled={busy || busyElsewhere} slotProps={{ htmlInput: { maxLength: 10000 } }}
      onChange={(event) => setText(event.target.value)} />
    <Button variant="contained" disabled={busy || busyElsewhere || !text.trim()} onClick={() => void run(
      () => confirmTranscript(interviewId, questionId, provisional.transcripcion.transcripcion_id, text.trim()),
      'Confirmando y registrando respuesta…',
    )}>Confirmar transcripción</Button>
    {status && <p role="status">{status}</p>}
    {error && <Alert severity="error">{error}</Alert>}
  </div>;

  return <div>
    <p>Graba o selecciona un audio para esta pregunta. El servidor lo validará antes de transcribir.</p>
    <input type="file" accept=".wav,.webm,.ogg,.mp3,.m4a,audio/*" aria-label="Archivo de respuesta de voz"
      disabled={busy || busyElsewhere || recording} onChange={(event) => {
        choose(event.currentTarget.files?.[0]); event.currentTarget.value = '';
      }} />
    <div className="form-actions">
      {!recording ? <Button variant="outlined" disabled={busy || busyElsewhere} onClick={() => void start()}>Grabar con micrófono</Button>
        : <><Button variant="outlined" onClick={stop}>Detener grabación</Button>
          <Button onClick={cancel}>Cancelar grabación</Button></>}
      <Button variant="contained" disabled={busy || busyElsewhere || recording || !file || file.size > MAX_AUDIO_BYTES}
        onClick={() => void run(async () => {
          await uploadAudio(interviewId, questionId, file!);
          return getInterview(interviewId);
        }, 'Transcribiendo con Whisper; puede tardar…')}>
        Transcribir audio
      </Button>
    </div>
    {busy && <CircularProgress size={17} aria-label="Procesando audio" />}
    {status && <p role="status">{status}</p>}
    {error && <Alert severity="error">{error}</Alert>}
  </div>;
}
