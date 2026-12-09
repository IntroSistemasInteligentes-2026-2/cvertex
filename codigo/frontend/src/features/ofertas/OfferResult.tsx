import ExpandMoreRounded from '@mui/icons-material/ExpandMoreRounded';
import { Alert, Typography } from '@mui/material';
import type { AnalysisWarning, OfferAnalysis } from '../../shared/api/offers';
import { RequirementList } from '../../shared/ui/RequirementBreakdown';
import { SimilarityScore } from '../../shared/ui/SimilarityScore';
import { TechnicalDetails } from '../../shared/ui/TechnicalDetails';
import { textExcerpt } from '../../shared/ui/textExcerpt';
import { OfferDetails } from './OfferDetails';

const warningMessages = {
  habilidades_no_indicadas: 'La oferta no incluye habilidades requeridas confirmadas.',
  experiencia_minima_no_indicada: 'No se indicó una experiencia mínima. Este requisito queda sin evaluar.',
  fuente_no_verificada: 'La fuente es declarada. Su contenido y la vigencia de la oferta quedan sin verificar.',
};

function OfferWarning({ warning }: { warning: AnalysisWarning }) {
  if (warning.codigo === 'texto_truncado') {
    const affected = warning.campo === 'oferta' ? 'El texto de la oferta' : 'El texto del perfil';
    return (
      <Alert severity="warning" role="note">
        {affected} es largo. La similitud se calculó con una parte del texto. La revisión de requisitos usa los datos confirmados completos.
      </Alert>
    );
  }

  return <Alert severity="info" role="note">{warningMessages[warning.codigo]}</Alert>;
}

export function OfferResult({ analysis }: { analysis: OfferAnalysis }) {
  return (
    <div className="offer-result">
      <section className="offer-result-section" aria-labelledby="offer-role-title">
        <Typography component="h3" variant="h3" id="offer-role-title">{analysis.oferta_analizada.cargo}</Typography>
        <p className="offer-result-context">{textExcerpt(analysis.oferta_analizada.descripcion)}</p>
      </section>
      <section className="offer-result-section" aria-labelledby="offer-requirements-title">
        <Typography component="h3" variant="h3" id="offer-requirements-title">Requisitos de la oferta</Typography>
        <RequirementList checks={analysis.comprobaciones_requisitos} emptyMessage="La oferta no incluye requisitos confirmados que podamos comprobar." />
        {analysis.comprobaciones_requisitos.some((check) => check.estado === 'sin_evidencia') && (
          <p className="evidence-note">Sin evidencia indica que falta información en tu perfil confirmado para comprobar ese requisito.</p>
        )}
      </section>
      {analysis.advertencias.length > 0 && (
        <section className="offer-warnings" aria-label="Advertencias del análisis">
          {analysis.advertencias.map((warning) => (
            <OfferWarning key={`${warning.codigo}:${warning.campo}`} warning={warning} />
          ))}
        </section>
      )}
      <details className="requirements">
        <summary>Ver datos de la oferta analizada <ExpandMoreRounded /></summary>
        <OfferDetails offer={analysis.oferta_analizada} />
      </details>
      <TechnicalDetails>
        <SimilarityScore label="Coseno semántico · escala de −1 a 1" score={analysis.puntaje_similitud} />
        <p>Modelo · {analysis.modelo} · {analysis.version_modelo}</p>
        <p>Perfil versión {analysis.perfil.version_perfil} · Política {analysis.version_politica}</p>
        {analysis.advertencias.map((warning) => warning.codigo === 'texto_truncado' && (
          <p key={warning.campo}>
            {warning.campo === 'oferta' ? 'Oferta' : 'Perfil'} · {warning.tokens_originales} tokens, con un límite de {warning.limite_tokens}
          </p>
        ))}
      </TechnicalDetails>
    </div>
  );
}
