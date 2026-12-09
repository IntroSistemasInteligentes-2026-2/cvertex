import PictureAsPdfOutlined from '@mui/icons-material/PictureAsPdfOutlined';
import UploadFileRounded from '@mui/icons-material/UploadFileRounded';
import { Alert, Button, CircularProgress, Typography } from '@mui/material';
import { useEffect, useRef, useState, type DragEvent } from 'react';
import { ApiError } from '../../shared/api/client';
import { MAX_CV_BYTES, extractProfile, type ExtractedProfile } from '../../shared/api/profiles';

interface CvUploadProps {
  activeFile?: string;
  busy: boolean;
  disabled?: boolean;
  onBusyChange: (busy: boolean) => void;
  onExtracted: (profile: ExtractedProfile, fileName: string) => void;
}

function validateFile(file: File) {
  const pdfMime = ['application/pdf', 'application/x-pdf', 'application/octet-stream', ''];
  if (!file.name.toLowerCase().endsWith('.pdf') || !pdfMime.includes(file.type)) {
    return 'Selecciona un archivo PDF.';
  }
  if (file.size === 0) return 'El PDF está vacío. Selecciona otro archivo.';
  if (file.size > MAX_CV_BYTES) return 'El PDF supera el tamaño máximo de 10 MiB.';
  return null;
}

export function CvUpload({ activeFile, busy, disabled, onBusyChange, onExtracted }: CvUploadProps) {
  const [selected, setSelected] = useState<File | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const restoreFocus = useRef(false);
  const extraction = useRef<AbortController | null>(null);
  const blocked = busy || disabled;

  useEffect(() => () => extraction.current?.abort(), []);

  useEffect(() => {
    if (!busy && restoreFocus.current) {
      restoreFocus.current = false;
      if (document.activeElement === document.body) heading.current?.focus();
    }
  }, [busy]);

  function select(files: FileList | null) {
    if (blocked || !files?.length) return;
    if (files.length > 1) {
      setError('Selecciona un solo CV en PDF.');
      setSelected(null);
      return;
    }
    const file = files[0];
    const invalid = validateFile(file);
    setError(invalid);
    setSelected(invalid ? null : file);
  }

  function drop(event: DragEvent<HTMLElement>) {
    event.preventDefault();
    setDragging(false);
    select(event.dataTransfer.files);
  }

  async function upload() {
    if (!selected || blocked || extraction.current) return;
    const controller = new AbortController();
    const file = selected;
    extraction.current = controller;
    setError(null);
    onBusyChange(true);

    try {
      const profile = await extractProfile(file, controller.signal);
      if (!controller.signal.aborted) {
        onExtracted(profile, file.name);
        setSelected(null);
        restoreFocus.current = true;
      }
    } catch (failure) {
      if (!controller.signal.aborted) {
        setError(failure instanceof ApiError ? failure.message : 'No se pudo extraer el CV. Tu borrador sigue aquí.');
      }
    } finally {
      extraction.current = null;
      if (!controller.signal.aborted) onBusyChange(false);
    }
  }

  return (
    <section
      className="cv-upload"
      aria-labelledby="cv-heading"
      data-dragging={dragging}
      onDragOver={(event) => {
        event.preventDefault();
        if (!blocked && event.dataTransfer.types.includes('Files')) setDragging(true);
      }}
      onDragLeave={(event) => {
        if (!(event.relatedTarget instanceof Node) || !event.currentTarget.contains(event.relatedTarget)) {
          setDragging(false);
        }
      }}
      onDrop={drop}
    >
      <div className="cv-upload-heading">
        <span className="feature-icon"><UploadFileRounded /></span>
        <div>
          <Typography component="h3" variant="h3" id="cv-heading" tabIndex={-1} ref={heading}>Cargar un CV</Typography>
          <p>Opcional. Arrastra o elige un PDF con texto seleccionable de hasta 10 MiB.</p>
        </div>
      </div>
      <input
        ref={input}
        type="file"
        accept=".pdf,application/pdf"
        aria-label="Archivo de CV"
        hidden
        onChange={(event) => {
          select(event.currentTarget.files);
          event.currentTarget.value = '';
        }}
      />
      {selected && <p className="cv-selected"><PictureAsPdfOutlined />{selected.name}</p>}
      {error && <Alert severity="error">{error}</Alert>}
      <div className="cv-actions">
        <Button size="small" variant="outlined" disabled={blocked} onClick={() => input.current?.click()}>
          {selected || activeFile ? 'Elegir otro PDF' : 'Elegir PDF'}
        </Button>
        {selected && (
          <Button size="small" variant="contained" disabled={blocked} onClick={() => void upload()}>
            Extraer datos
          </Button>
        )}
      </div>
      {busy ? (
        <p className="inline-progress" role="status">
          <CircularProgress size={17} aria-hidden="true" /> Extrayendo datos del CV…
        </p>
      ) : activeFile && (
        <p className="cv-active" role="status">CV cargado · {activeFile}. Revisa los datos del borrador.</p>
      )}
    </section>
  );
}
