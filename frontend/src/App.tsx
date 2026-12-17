import { MotionConfig } from "framer-motion";
import { lazy, Suspense, useEffect } from "react";
import { BrowserRouter, Route, Routes, useLocation } from "react-router-dom";
import { ThemeProvider } from "./lib/theme";
import Landing from "./pages/Landing";

// Recharts lives only on the dashboard: keep it out of the landing-page bundle.
const MissionControl = lazy(() => import("./pages/MissionControl"));

function ScrollToTop() {
  const { pathname } = useLocation();
  useEffect(() => {
    try {
      if (window.location.hash === "#architecture" && pathname === "/") {
        const id=requestAnimationFrame(()=>document.getElementById("architecture")?.scrollIntoView({behavior:"instant"}));
        return ()=>cancelAnimationFrame(id);
      }
      window.scrollTo(0, 0);
    } catch {
      /* jsdom */
    }
  }, [pathname]);
  return null;
}

export function AppRoutes() {
  return (
    <ThemeProvider>
      <MotionConfig reducedMotion="user">
        <ScrollToTop />
        <Suspense fallback={<div className="min-h-screen" />}>
          <Routes>
            <Route path="/" element={<Landing />} />
            <Route path="/app" element={<MissionControl />} />
            <Route path="*" element={<Landing />} />
          </Routes>
        </Suspense>
      </MotionConfig>
    </ThemeProvider>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <AppRoutes />
    </BrowserRouter>
  );
}
