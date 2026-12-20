import React from "react";
import { Routes, Route, Navigate, useLocation } from "react-router-dom";
import LoginPage from "./pages/LoginPage.jsx";
import RegisterPage from "./pages/RegisterPage.jsx";
import ConsumerDashboard from "./pages/ConsumerDashboard.jsx";
import DeveloperDashboard from "./pages/DeveloperDashboard.jsx";
import Header from "./components/Header.jsx";
import SessionTerminatedModal from "./components/SessionTerminatedModal.jsx";
import MatrixRain from "./components/MatrixRain.jsx";
import { useAuth } from "./context/AuthContext.jsx";
import PersonaGallery from "./components/PersonaGallery";

function RequireAuth({ children, role }) {
  const { user } = useAuth();
  const location = useLocation();

  if (!user) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }
  if (role && user.role !== role) {
    return <Navigate to={user.role === "developer" ? "/playground" : "/panel"} replace />;
  }
  return children;
}

function AppShell({ children }) {
  return (
    <div className="relative min-h-screen">
      <MatrixRain intensity={0.35} />
      <div className="crt-overlay" />
      <Header />
      <main className="relative z-10">{children}</main>
    </div>
  );
}

export default function App() {
  const { user, sessionExpired } = useAuth();

  return (
    <>
      {sessionExpired && <SessionTerminatedModal />}
      <Routes>
        <Route path="/login" element={user ? <Navigate to={user.role === "developer" ? "/playground" : "/panel"} replace /> : <LoginPage />} />
        <Route path="/register" element={user ? <Navigate to="/panel" replace /> : <RegisterPage />} />

        <Route
          path="/panel"
          element={
            <RequireAuth role="user">
              <AppShell>
                <ConsumerDashboard />
              </AppShell>
            </RequireAuth>
          }
        />
        <Route path="/gallery" element={<RequireAuth><AppShell><PersonaGallery /></AppShell></RequireAuth>} />
        <Route
          path="/playground"
          element={
            <RequireAuth role="developer">
              <AppShell>
                <DeveloperDashboard />
              </AppShell>
            </RequireAuth>
          }
        />

        <Route
          path="*"
          element={<Navigate to={user ? (user.role === "developer" ? "/playground" : "/panel") : "/login"} replace />}
        />
      </Routes>
    </>
  );
}
