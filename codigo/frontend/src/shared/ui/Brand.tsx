import { Link } from 'react-router';

export function Brand() {
  return (
    <Link to="/" className="brand" aria-label="CVertex, inicio">
      <span className="brand-mark" aria-hidden="true" />
      <span>CVertex</span>
    </Link>
  );
}
