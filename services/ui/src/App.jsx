import { useState } from 'react';
import { BrowserRouter, Navigate, NavLink, Route, Routes, useLocation } from 'react-router-dom';
import { loadRun } from './activeRun.js';
import { isLoggedIn, setToken } from './api.js';
import Icon from './components/Icon.jsx';
import { TraceProvider } from './components/TraceDrawer.jsx';
import Discover from './pages/Discover.jsx';
import Home from './pages/Home.jsx';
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
  { to: '/home', label: 'How it works', icon: 'home' },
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

// A run still going on Validate or Discover shows a dot beside that link, so
// it is easy to get back to after visiting another page.
function SideNav() {
  useLocation();
  const live = {
    '/validate': Boolean(loadRun('validate')?.runId),
    '/discover': Boolean(loadRun('discover')?.runId),
  };
  return (
    <nav className="side-nav" aria-label="main">
      {LINKS.map((l) => (
        <NavLink key={l.to} to={l.to}>
          <Icon name={l.icon} />
          <span>{l.label}</span>
          {live[l.to] && <span className="nav-live" aria-label="run in progress" />}
        </NavLink>
      ))}
    </nav>
  );
}

// Each page fades in when the route changes
function RouteFrame({ fresh }) {
  const location = useLocation();
  return (
    <div className="route-frame" key={location.pathname}>
      <Routes location={location}>
        <Route path="/" element={<Navigate to={fresh ? '/profile' : '/home'} />} />
        <Route path="/home" element={<Home />} />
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
          <SideNav />
          <div className="side-foot">
            <ThemeToggle />
            <button type="button" className="ghost logout" onClick={() => { setToken(null); setLogged(false); }}>
              <Icon name="logout" />
              <span>Log out</span>
            </button>
          </div>
        </aside>
        <div className="content">
          <RouteFrame fresh={fresh} />
        </div>
      </div>
      </TraceProvider>
    </BrowserRouter>
  );
}
