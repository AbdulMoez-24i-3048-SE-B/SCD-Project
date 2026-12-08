import { useState } from 'react';
import { BrowserRouter, Navigate, NavLink, Route, Routes } from 'react-router-dom';
import { isLoggedIn, setToken } from './api.js';
import Icon from './components/Icon.jsx';
import { TraceProvider } from './components/TraceDrawer.jsx';
import Discover from './pages/Discover.jsx';
import History from './pages/History.jsx';
import Idea from './pages/Idea.jsx';
import Knowledge from './pages/Knowledge.jsx';
import Login from './pages/Login.jsx';
import Ops from './pages/Ops.jsx';
import Profile from './pages/Profile.jsx';
import Trace from './pages/Trace.jsx';
import Validate from './pages/Validate.jsx';
import { getTheme, setTheme } from './theme.js';

const LINKS = [
  { to: '/discover', label: 'Discover', icon: 'discover' },
  { to: '/validate', label: 'Validate', icon: 'validate' },
  { to: '/history', label: 'History', icon: 'history' },
  { to: '/knowledge', label: 'Knowledge base', icon: 'kb' },
  { to: '/ops', label: 'AgentOps', icon: 'ops' },
  { to: '/profile', label: 'Profile', icon: 'profile' },
];

function ThemeToggle() {
  const [theme, setLocal] = useState(getTheme());
  const next = theme === 'dark' ? 'light' : 'dark';
  return (
    <button
      type="button"
      className="ghost icon-btn"
      aria-label={`Switch to ${next} mode`}
      title={`Switch to ${next} mode`}
      onClick={() => { setTheme(next); setLocal(next); }}
    >
      <Icon name={theme === 'dark' ? 'sun' : 'moon'} />
    </button>
  );
}

export default function App() {
  const [logged, setLogged] = useState(isLoggedIn());
  const [fresh, setFresh] = useState(false);

  if (!logged) {
    return <Login onLogin={(isNew) => { setFresh(isNew); setLogged(true); }} toggle={<ThemeToggle />} />;
  }
  return (
    <BrowserRouter>
      <TraceProvider>
      <div className="shell">
        <aside className="sidebar">
          <div className="brand">
            <span className="brand-mark"><Icon name="logo" size={20} /></span>
            <span className="brand-name">Idea Validator</span>
          </div>
          <nav className="side-nav" aria-label="main">
            {LINKS.map((l) => (
              <NavLink key={l.to} to={l.to}>
                <Icon name={l.icon} />
                <span>{l.label}</span>
              </NavLink>
            ))}
          </nav>
          <div className="side-foot">
            <ThemeToggle />
            <button type="button" className="ghost logout" onClick={() => { setToken(null); setLogged(false); }}>
              <Icon name="logout" />
              <span>Log out</span>
            </button>
          </div>
        </aside>
        <div className="content">
          <Routes>
            <Route path="/" element={<Navigate to={fresh ? '/profile' : '/discover'} />} />
            <Route path="/discover" element={<Discover />} />
            <Route path="/validate" element={<Validate />} />
            <Route path="/history" element={<History />} />
            <Route path="/profile" element={<Profile />} />
            <Route path="/ideas/:ideaId" element={<Idea />} />
            <Route path="/knowledge" element={<Knowledge />} />
            <Route path="/ops" element={<Ops />} />
            <Route path="/runs/:runId/trace" element={<Trace />} />
          </Routes>
        </div>
      </div>
      </TraceProvider>
    </BrowserRouter>
  );
}
