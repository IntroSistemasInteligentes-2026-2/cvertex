import ExpandMoreRounded from '@mui/icons-material/ExpandMoreRounded';
import type { ReactNode } from 'react';

export function TechnicalDetails({ children }: { children: ReactNode }) {
  return (
    <details className="requirements technical-details">
      <summary>Detalles técnicos <ExpandMoreRounded /></summary>
      {children}
    </details>
  );
}
