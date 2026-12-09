import { Alert, Button, CircularProgress } from '@mui/material';
import { useState } from 'react';
import { useNavigate } from 'react-router';
import { createChat } from '../../shared/api/chats';
import { ApiError } from '../../shared/api/client';
import type { ProfileReference, ReviewedProfile } from '../../shared/api/profiles';
import type { Recommendation, RecommendationMethod } from '../../shared/api/recommendations';

interface Props {
  profile?: ReviewedProfile & ProfileReference;
  method?: RecommendationMethod;
  vacancy?: Recommendation;
  interviewId?: string;
  label: string;
  disabled?: boolean;
}

export function StartConversation({ profile, method, vacancy, interviewId, label, disabled }: Props) {
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function start() {
    if (busy || disabled) return;
    setBusy(true);
    setError(null);
    try {
      const chat = await createChat({ profile, method, vacancy, interviewId });
      navigate(`/asistente/${encodeURIComponent(chat.conversacion_id)}`);
    } catch (failure) {
      setError(failure instanceof ApiError ? failure.message : 'No se pudo crear la conversación.');
    } finally {
      setBusy(false);
    }
  }

  return <>
    <Button variant="outlined" disabled={disabled || busy} onClick={() => void start()}>
      {busy && <CircularProgress size={16} />} {label}
    </Button>
    {error && <Alert severity="error">{error}</Alert>}
  </>;
}
