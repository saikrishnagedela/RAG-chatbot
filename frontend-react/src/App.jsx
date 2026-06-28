import { Suspense, lazy, useEffect } from 'react';
import { Routes, Route, Navigate, useLocation } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import { useAuth } from './context/AuthContext';
import Sidebar from './components/Sidebar';
import LoadingScreen from './components/LoadingScreen';

const Login        = lazy(() => import('./pages/Login'));
const Register     = lazy(() => import('./pages/Register'));
const Chat         = lazy(() => import('./pages/Chat'));
const Dashboard    = lazy(() => import('./pages/Dashboard'));
const Profile      = lazy(() => import('./pages/Profile'));
const Settings     = lazy(() => import('./pages/Settings'));
const Watchlist    = lazy(() => import('./pages/Watchlist'));

function Protected({ children }) {
  const user = useAuth((s) => s.user);
  const loc  = useLocation();
  if (!user) return <Navigate to="/login" replace state={{ from: loc.pathname }} />;
  return children;
}

function Shell({ children }) {
  return (
    <div className="flex h-screen w-screen overflow-hidden">
      <Sidebar />
      <main className="flex-1 overflow-hidden">{children}</main>
    </div>
  );
}

export default function App() {
  const loadMe = useAuth((s) => s.loadMe);
  const loc = useLocation();
  useEffect(() => { loadMe(); }, [loadMe]);

  return (
    <AnimatePresence mode="wait">
      <Suspense fallback={<LoadingScreen />}>
        <Routes location={loc} key={loc.pathname}>
          <Route path="/login"    element={<Login />} />
          <Route path="/register" element={<Register />} />

          <Route path="/chat"        element={<Protected><Shell><Chat /></Shell></Protected>} />
          <Route path="/dashboard"   element={<Protected><Shell><Dashboard /></Shell></Protected>} />
          <Route path="/profile"     element={<Protected><Shell><Profile /></Shell></Protected>} />
          <Route path="/settings"    element={<Protected><Shell><Settings /></Shell></Protected>} />
          <Route path="/watchlist"   element={<Protected><Shell><Watchlist /></Shell></Protected>} />

          <Route path="/" element={<Navigate to="/chat" replace />} />
          <Route path="*" element={<Navigate to="/chat" replace />} />
        </Routes>
      </Suspense>
    </AnimatePresence>
  );
}
