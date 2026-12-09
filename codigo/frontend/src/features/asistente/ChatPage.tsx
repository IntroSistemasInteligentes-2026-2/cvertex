import { Alert, Button, CircularProgress, TextField, Typography } from '@mui/material';
import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Link, useNavigate, useParams } from 'react-router';
import { deleteChat, getChat, sendChatMessage, type ChatView } from '../../shared/api/chats';
import { ApiError } from '../../shared/api/client';

export function ChatPage() {
  const { conversacionId } = useParams();
  const id = conversacionId ?? '';
  const navigate = useNavigate();
  const [chat, setChat] = useState<ChatView | null>(null);
  const [draft, setDraft] = useState('');
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const pending = useRef<{ id: string; text: string } | null>(null);
  const currentId = useRef(id);
  currentId.current = id;

  useEffect(() => {
    const controller = new AbortController();
    setChat(null);
    setError(null);
    setLoading(true);
    setDraft('');
    pending.current = null;
    void getChat(id, controller.signal).then((result) => {
      if (!controller.signal.aborted && result.conversacion_id === id) setChat(result);
    }).catch((failure) => {
      if (!controller.signal.aborted && failure instanceof ApiError && failure.status === 410) setChat(null);
      if (!controller.signal.aborted) setError(failure instanceof ApiError ? failure.message : 'No se pudo recuperar la conversación.');
    }).finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [id]);

  async function refresh() {
    try {
      const result = await getChat(id);
      if (currentId.current === id) {
        setChat(result);
        if (pending.current && result.mensajes.some((message) => message.mensaje_id === pending.current?.id)) {
          pending.current = null;
          setDraft('');
        }
      }
    } catch (failure) {
      if (currentId.current === id && failure instanceof ApiError && failure.status === 410) setChat(null);
      if (currentId.current === id) setError(failure instanceof ApiError ? failure.message : 'No se pudo actualizar el historial.');
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = draft.trim();
    if (!text || sending || chat?.estado === 'procesando') return;
    const request = pending.current?.text === text ? pending.current : { id: `mensaje_${crypto.randomUUID().replaceAll('-', '')}`, text };
    pending.current = request;
    setSending(true);
    setError(null);
    try {
      const result = await sendChatMessage(id, request.id, text);
      if (currentId.current === id) {
        setChat(result);
        setDraft('');
        pending.current = null;
      }
    } catch (failure) {
      if (currentId.current === id) {
        if (failure instanceof ApiError && failure.status === 410) setChat(null);
        setError(failure instanceof ApiError ? failure.message : 'No se pudo enviar el mensaje.');
        await refresh();
      }
    } finally {
      if (currentId.current === id) setSending(false);
    }
  }

  async function remove() {
    if (sending || deleting || !window.confirm('¿Eliminar esta conversación y todos sus mensajes de CVertex?')) return;
    setDeleting(true);
    setError(null);
    try { await deleteChat(id); navigate('/perfil'); }
    catch (failure) { setError(failure instanceof ApiError ? failure.message : 'No se pudo eliminar la conversación.'); }
    finally { setDeleting(false); }
  }

  if (loading) return <div className="site-container workspace"><p role="status"><CircularProgress size={18} /> Recuperando conversación…</p></div>;
  if (!chat) return <div className="site-container workspace"><Alert severity="error">{error ?? 'No se encontró la conversación.'}</Alert>
    <Button component={Link} to="/perfil">Ir a mi perfil</Button></div>;

  return <div className="site-container workspace recommendations">
    <div className="workspace-intro">
      <Typography component="h1" variant="h1">Orientación profesional</Typography>
      <p>Perfil {chat.perfil_id}, versión {chat.version_perfil} · Método {chat.metodo_recomendacion}
        {chat.vacante_id ? ` · Vacante ${chat.vacante_id}` : ''}
        {chat.entrevista_id ? ` · Entrevista ${chat.entrevista_id}` : ''}</p>
      <Button onClick={() => void refresh()} disabled={sending}>Actualizar historial</Button>
      <Button color="error" disabled={sending || deleting || chat.estado === 'procesando'}
        onClick={() => void remove()}>Eliminar conversación</Button>
    </div>
    {error && <Alert severity="error">{error}</Alert>}
    {chat.estado === 'procesando' && <Alert severity="info">Hay un mensaje en procesamiento. Actualiza el historial antes de reintentar.</Alert>}
    {chat.mensajes.map((message) => <section className="surface" key={message.mensaje_id}>
      <Typography component="h2" variant="h3">Tu pregunta</Typography>
      <p>{message.texto_usuario}</p>
      <Typography component="h3" variant="h3">Orientación</Typography>
      {message.estado === 'informacion_insuficiente' && <Alert severity="info">Información insuficiente para una conclusión completa.</Alert>}
      <p>{message.respuesta}</p>
      {message.advertencias.length > 0 && <ul>{message.advertencias.map((warning, i) => <li key={i}>{warning}</li>)}</ul>}
      <Typography component="h4" variant="h3">Fuentes</Typography>
      <ul>{message.evidencias.map((evidence) => <li key={evidence.evidencia_id}>
        {evidence.origen} · {evidence.campo}: {evidence.valor}
      </li>)}</ul>
      <small>Modelo: {message.modelo === 'determinista' ? 'respuesta determinista' : message.modelo}</small>
    </section>)}
    <section className="surface">
      <form onSubmit={(event) => void submit(event)}>
        <TextField label="Escribe tu pregunta" fullWidth multiline minRows={2} value={draft}
          disabled={sending || chat.estado === 'procesando'}
          slotProps={{ htmlInput: { maxLength: 500 } }}
          helperText={`${draft.length}/500 caracteres`}
          onChange={(event) => { setDraft(event.target.value); pending.current = null; }} />
        <Button type="submit" variant="contained" disabled={sending || chat.estado === 'procesando' || !draft.trim()}>
          Enviar mensaje
        </Button>
      </form>
      {sending && <p role="status"><CircularProgress size={17} /> Generando orientación; Qwen3 puede tardar varios minutos…</p>}
    </section>
  </div>;
}
