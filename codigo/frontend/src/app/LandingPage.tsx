import ArrowForwardRounded from '@mui/icons-material/ArrowForwardRounded';
import CheckCircleRounded from '@mui/icons-material/CheckCircleRounded';
import ExploreOutlined from '@mui/icons-material/ExploreOutlined';
import FactCheckOutlined from '@mui/icons-material/FactCheckOutlined';
import LocationOnOutlined from '@mui/icons-material/LocationOnOutlined';
import PersonOutlineRounded from '@mui/icons-material/PersonOutlineRounded';
import { Button, Chip, Typography } from '@mui/material';
import { Link } from 'react-router';

const steps = [
  {
    icon: PersonOutlineRounded,
    title: 'Crea tu perfil',
    description: 'Reúne lo que sabes hacer, tu experiencia y el cargo que te interesa.',
  },
  {
    icon: ExploreOutlined,
    title: 'Explora recomendaciones',
    description: 'Encuentra hasta cinco oportunidades del catálogo según la similitud con tu perfil.',
  },
  {
    icon: FactCheckOutlined,
    title: 'Revisa los requisitos',
    description: 'Entiende qué coincide, qué falta por verificar y dónde puedes completar tu perfil.',
  },
];

export function LandingPage() {
  return (
    <>
      <section className="site-container hero" aria-labelledby="landing-title">
        <div className="hero-copy">
          <Typography className="hero-title" id="landing-title" variant="h1">
            Descubre oportunidades <span>para tu perfil.</span>
          </Typography>
          <p>
            Crea tu perfil profesional, explora recomendaciones del catálogo y entiende
            qué requisitos coinciden con tus habilidades.
          </p>
          <div className="hero-actions">
            <Button component={Link} to="/perfil" variant="contained" size="large" endIcon={<ArrowForwardRounded />}>
              Crear mi perfil
            </Button>
            <Button component={Link} to="/#como-funciona" size="large">
              Cómo funciona
            </Button>
          </div>
        </div>
        <aside className="hero-visual" aria-label="Ejemplo de una recomendación">
          <div className="hero-orbit" aria-hidden="true" />
          <div className="hero-orbit hero-orbit-inner" aria-hidden="true" />
          <span className="hero-star" aria-hidden="true">✦</span>
          <div className="hero-example">
            <div className="hero-example-header">
              <span className="feature-icon"><ExploreOutlined /></span>
              <span>Ejemplo de recomendación</span>
            </div>
            <Typography variant="h3" component="p" className="example-title">Analista de datos</Typography>
            <p className="example-location"><LocationOnOutlined /> Bogotá · Híbrido</p>
            <div className="example-skills">
              <Chip size="small" label="Python" />
              <Chip size="small" label="SQL" />
            </div>
            <div className="example-score"><span>Habilidad por confirmar</span><strong>SQL</strong></div>
          </div>
          <div className="hero-evidence">
            <CheckCircleRounded />
            <div><strong>Python</strong><span>Requisito que coincide</span></div>
          </div>
        </aside>
      </section>
      <section className="landing-steps" id="como-funciona" tabIndex={-1} aria-labelledby="steps-title">
        <div className="site-container">
          <div className="steps-heading">
            <Typography id="steps-title" variant="h2">Cómo funciona</Typography>
            <p>El catálogo de demostración contiene datos ficticios.</p>
          </div>
          <ol className="steps-grid">
            {steps.map(({ icon: Icon, title, description }) => (
              <li className="step-card" key={title}>
                <span className="feature-icon"><Icon fontSize="small" /></span>
                <Typography component="h3" variant="h3">{title}</Typography>
                <p>{description}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>
    </>
  );
}
