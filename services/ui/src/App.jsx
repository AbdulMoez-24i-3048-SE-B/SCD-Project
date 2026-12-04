import { useState } from 'react';
import { BrowserRouter, Navigate, NavLink, Route, Routes } from 'react-router-dom';
import { isLoggedIn, setToken } from './api.js';
import Discover from './pages/Discover.jsx';
import History from './pages/History.jsx';
import Idea from './pages/Idea.jsx';
import Login from './pages/Login.jsx';
import Profile from './pages/Profile.jsx';
import Validate from './pages/Validate.jsx';

export default function App() {
  const [logged, setLogged] = useState(isLoggedIn());
  const [fresh, setFresh] = useState(false);

  if (!logged) {
    return <Login onLogin={(isNew) => { setFresh(isNew); setLogged(true); }} />;
  }
  return (
    <BrowserRouter>
      <nav className="top">
        <span className="brand">Idea Validator</span>
        <NavLink to="/discover">Discover</NavLink>
        <NavLink to="/validate">Validate</NavLink>
        <NavLink to="/history">History</NavLink>
        <NavLink to="/profile">Profile</NavLink>
        <button type="button" className="link" onClick={() => { setToken(null); setLogged(false); }}>Log out</button>
      </nav>
      <Routes>
        <Route path="/" element={<Navigate to={fresh ? '/profile' : '/discover'} />} />
        <Route path="/discover" element={<Discover />} />
        <Route path="/validate" element={<Validate />} />
        <Route path="/history" element={<History />} />
        <Route path="/profile" element={<Profile />} />
        <Route path="/ideas/:ideaId" element={<Idea />} />
      </Routes>
    </BrowserRouter>
  );
}
