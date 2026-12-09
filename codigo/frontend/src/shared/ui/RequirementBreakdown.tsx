import CheckCircleOutlineRounded from '@mui/icons-material/CheckCircleOutlineRounded';
import HelpOutlineRounded from '@mui/icons-material/HelpOutlineRounded';
import RemoveCircleOutlineRounded from '@mui/icons-material/RemoveCircleOutlineRounded';
import type { RequirementCheck } from '../api/recommendations';

const states = {
  cumple: { label: 'Cumple', Icon: CheckCircleOutlineRounded },
  no_cumple: { label: 'No cumple', Icon: RemoveCircleOutlineRounded },
  sin_evidencia: { label: 'Sin evidencia', Icon: HelpOutlineRounded },
};

function Requirement({ check }: { check: RequirementCheck }) {
  const { Icon, label } = states[check.estado];
  const isExperience = check.requisito === 'experiencia_minima_meses';
  const requirement = isExperience
    ? `Experiencia mínima · ${check.valor_requerido} ${check.valor_requerido === 1 ? 'mes' : 'meses'}`
    : check.valor_requerido ?? check.requisito;

  return (
    <li className="requirement-row">
      <div>
        {requirement}
        {isExperience && check.valor_perfil !== null && (
          <small>Tu perfil indica {check.valor_perfil} {check.valor_perfil === 1 ? 'mes' : 'meses'}</small>
        )}
      </div>
      <span className={`requirement-state ${check.estado}`}><Icon />{label}</span>
    </li>
  );
}

export function RequirementList({ checks, emptyMessage }: { checks: RequirementCheck[]; emptyMessage: string }) {
  if (!checks.length) return <p>{emptyMessage}</p>;

  return (
    <ul className="requirement-list">
      {checks.map((check) => (
        <Requirement key={`${check.requisito}:${check.valor_requerido}`} check={check} />
      ))}
    </ul>
  );
}
