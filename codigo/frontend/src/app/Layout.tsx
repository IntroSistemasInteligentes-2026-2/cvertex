import ArrowForwardRounded from '@mui/icons-material/ArrowForwardRounded';
import MenuRounded from '@mui/icons-material/MenuRounded';
import { Button, CircularProgress, IconButton, Menu, MenuItem } from '@mui/material';
import { Suspense, useEffect, useRef, useState } from 'react';
import { Link, NavLink, Outlet, useLocation } from 'react-router';
import { Brand } from '../shared/ui/Brand';

const links = [
  { to: '/', label: 'Inicio' },
  { to: '/perfil', label: 'Mi perfil' },
  { to: '/recomendaciones', label: 'Oportunidades para mí' },
  { to: '/analizar-oferta', label: 'Analizar una oferta' },
];

export function Layout() {
  const location = useLocation();
  const previousLocation = useRef(location);
  const main = useRef<HTMLElement>(null);
  const [menuAnchor, setMenuAnchor] = useState<HTMLElement | null>(null);

  useEffect(() => {
    const navigated = previousLocation.current !== location;
    previousLocation.current = location;
    const titles: Record<string, string> = {
      '/': 'CVertex — Descubre oportunidades para tu perfil',
      '/perfil': 'Mi perfil · CVertex',
      '/recomendaciones': 'Oportunidades para mí · CVertex',
      '/academico': 'Espacio académico · CVertex',
      '/analizar-oferta': 'Analizar una oferta · CVertex',
    };
    document.title = titles[location.pathname] ??
      (location.pathname.startsWith('/entrevistas/') ? 'Entrevista · CVertex' :
        location.pathname.startsWith('/asistente/') ? 'Orientación profesional · CVertex' : 'Página no encontrada · CVertex');

    if (location.hash === '#como-funciona') {
      const section = document.getElementById('como-funciona');
      section?.scrollIntoView();
      if (navigated) section?.focus({ preventScroll: true });
    } else if (navigated) {
      window.scrollTo(0, 0);
      main.current?.focus({ preventScroll: true });
    }
  }, [location]);

  return (
    <>
      <a className="skip-link" href="#contenido">Saltar al contenido</a>
      <header className="site-header">
        <div className="site-container header-inner">
          <Brand />
          <nav aria-label="Navegación principal" className="desktop-nav">
            {links.map(({ to, label }) => <NavLink key={to} to={to}>{label}</NavLink>)}
          </nav>
          <div className="header-action">
            {location.pathname === '/' && (
              <Button component={Link} to="/perfil" variant="outlined" endIcon={<ArrowForwardRounded />}>
                Crear mi perfil
              </Button>
            )}
          </div>
          <div className="mobile-nav">
            <IconButton
              id="navigation-toggle"
              aria-label="Abrir menú"
              aria-haspopup="menu"
              aria-expanded={Boolean(menuAnchor)}
              aria-controls={menuAnchor ? 'mobile-navigation' : undefined}
              onClick={(event) => setMenuAnchor(event.currentTarget)}
            >
              <MenuRounded />
            </IconButton>
            <Menu
              id="mobile-navigation"
              anchorEl={menuAnchor}
              open={Boolean(menuAnchor)}
              onClose={() => setMenuAnchor(null)}
              slotProps={{ list: { 'aria-labelledby': 'navigation-toggle' } }}
            >
              {links.map(({ to, label }) => (
                <MenuItem
                  key={to}
                  component={Link}
                  to={to}
                  aria-current={location.pathname === to ? 'page' : undefined}
                  onClick={() => setMenuAnchor(null)}
                >
                  {label}
                </MenuItem>
              ))}
            </Menu>
          </div>
        </div>
      </header>
      <main id="contenido" ref={main} tabIndex={-1}>
        <Suspense fallback={
          <div className="site-container workspace" role="status">
            <span className="inline-progress"><CircularProgress size={17} aria-hidden="true" /> Cargando pantalla…</span>
          </div>
        }>
          <Outlet />
        </Suspense>
      </main>
      <footer className="site-footer">
        <div className="site-container footer-inner">
          <Brand />
          <NavLink to="/academico">Espacio académico</NavLink>
          <p>Orientación profesional para personas candidatas.</p>
        </div>
      </footer>
    </>
  );
}
