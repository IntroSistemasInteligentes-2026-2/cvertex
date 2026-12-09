import { Chip } from '@mui/material';
import type { ExternalOffer } from '../../shared/api/offers';

export function OfferDetails({ offer }: { offer: ExternalOffer }) {
  const months = offer.experiencia_minima_meses;
  const source = offer.fuente;

  return (
    <dl className="profile-details">
      <div><dt>Cargo</dt><dd>{offer.cargo}</dd></div>
      <div>
        <dt>Descripción</dt>
        <dd className="offer-description" tabIndex={0}>{offer.descripcion}</dd>
      </div>
      <div>
        <dt>Habilidades requeridas</dt>
        <dd className="chip-list">
          {offer.habilidades_requeridas.length
            ? offer.habilidades_requeridas.map((skill, index) => <Chip key={index} label={skill} size="small" />)
            : 'Sin habilidades indicadas'}
        </dd>
      </div>
      <div>
        <dt>Experiencia mínima</dt>
        <dd>{months === null ? 'Sin indicar' : `${months} ${months === 1 ? 'mes' : 'meses'}`}</dd>
      </div>
      {source && (
        <div>
          <dt>Fuente declarada</dt>
          <dd>{[source.nombre, source.url].filter(Boolean).join('\n')}</dd>
        </div>
      )}
    </dl>
  );
}
