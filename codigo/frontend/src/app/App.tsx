import { Button, Typography } from '@mui/material';
import { lazy, useState } from 'react';
import { Link, Route, Routes } from 'react-router';
import { ProfileSessionProvider } from '../features/perfil/ProfileSession';
import { emptyOfferDraft } from '../features/ofertas/offerDraft';
import { LandingPage } from './LandingPage';
import { Layout } from './Layout';

const ProfilePage = lazy(async () => ({
  default: (await import('../features/perfil/ProfilePage')).ProfilePage,
}));
const RecommendationsPage = lazy(async () => ({
  default: (await import('../features/recomendaciones/RecommendationsPage')).RecommendationsPage,
}));
const InterviewPage = lazy(async () => ({
  default: (await import('../features/entrevistas/InterviewPage')).InterviewPage,
}));
const ChatPage = lazy(async () => ({
  default: (await import('../features/asistente/ChatPage')).ChatPage,
}));
const OfferAnalysisPage = lazy(async () => ({
  default: (await import('../features/ofertas/OfferAnalysisPage')).OfferAnalysisPage,
}));

export function App() {
  const [offerDraft, setOfferDraft] = useState(emptyOfferDraft);

  return (
    <ProfileSessionProvider>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<LandingPage />} />
          <Route path="perfil" element={<ProfilePage />} />
          <Route path="recomendaciones" element={<RecommendationsPage />} />
          <Route path="entrevistas/:entrevistaId" element={<InterviewPage />} />
          <Route path="asistente/:conversacionId" element={<ChatPage />} />
          <Route path="academico" element={<RecommendationsPage academic />} />
          <Route
            path="analizar-oferta"
            element={<OfferAnalysisPage draft={offerDraft} onDraftChange={setOfferDraft} />}
          />
          <Route path="*" element={
            <div className="site-container workspace">
              <section className="surface empty-state">
                <Typography variant="h3" component="h1">Página no encontrada</Typography>
                <Button component={Link} to="/" variant="contained">Volver al inicio</Button>
              </section>
            </div>
          } />
        </Route>
      </Routes>
    </ProfileSessionProvider>
  );
}
