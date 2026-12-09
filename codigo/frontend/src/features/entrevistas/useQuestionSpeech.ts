import { useEffect, useRef, useState } from 'react';

export function useQuestionSpeech() {
  const [supported, setSupported] = useState(() =>
    typeof window !== 'undefined' && typeof window.speechSynthesis !== 'undefined' &&
    typeof window.SpeechSynthesisUtterance === 'function');
  const [speakingId, setSpeakingId] = useState<string | null>(null);
  const current = useRef<SpeechSynthesisUtterance | null>(null);

  function stop() {
    if (typeof window !== 'undefined' && window.speechSynthesis) window.speechSynthesis.cancel();
    current.current = null;
    setSpeakingId(null);
  }

  function play(id: string, text: string) {
    if (!supported || !window.speechSynthesis) return;
    stop();
    const utterance = new SpeechSynthesisUtterance(text);
    const voices = window.speechSynthesis.getVoices();
    utterance.voice = voices.find((voice) => voice.lang.toLowerCase() === 'es-co')
      ?? voices.find((voice) => voice.lang.toLowerCase().startsWith('es')) ?? null;
    utterance.lang = utterance.voice?.lang ?? 'es-CO';
    utterance.rate = 1;
    const finish = () => {
      if (current.current === utterance) { current.current = null; setSpeakingId(null); }
    };
    utterance.onend = finish;
    utterance.onerror = finish;
    current.current = utterance;
    setSpeakingId(id);
    try { window.speechSynthesis.speak(utterance); }
    catch { current.current = null; setSpeakingId(null); setSupported(false); }
  }

  useEffect(() => () => {
    if (typeof window !== 'undefined' && window.speechSynthesis) window.speechSynthesis.cancel();
    current.current = null;
  }, []);

  return { supported, speakingId, play, stop };
}
