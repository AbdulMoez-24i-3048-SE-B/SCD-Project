import { useState } from 'react';
import { api, setToken } from '../api.js';
import Icon from '../components/Icon.jsx';

export default function Login({ onLogin, toggle }) {
  const [mode, setMode] = useState('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState(null);
  const [sending, setSending] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setError(null);
    setSending(true);
    try {
      const res = await api(mode === 'login' ? '/auth/login' : '/auth/register', {
        method: 'POST',
        body: { email, password },
      });
      setToken(res.token);
      onLogin(mode === 'register');
    } catch (err) {
      setError(err.message);
      setSending(false);
    }
  }

  return (
    <div className="auth">
      <div className="auth-toggle">{toggle}</div>
      <main className="auth-main">
        <div className="auth-brand">
          <span className="brand-mark brand-lg"><Icon name="logo" size={28} /></span>
          <h1>Idea Validator</h1>
          <p className="muted">Find a project idea that fits you, or check your own with evidence.</p>
        </div>
        <form className="card auth-card" onSubmit={submit}>
          <h2>{mode === 'login' ? 'Welcome back' : 'Create your account'}</h2>
          <label>Email<input type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} /></label>
          <label>
            <span>Password</span>
            <input
              type="password"
              required
              minLength={8}
              autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </label>
          {error && <p className="error" role="alert">{error}</p>}
          <button type="submit" className="block" disabled={sending}>{mode === 'login' ? 'Log in' : 'Create account'}</button>
          <button type="button" className="link center" onClick={() => setMode(mode === 'login' ? 'register' : 'login')}>
            {mode === 'login' ? 'No account yet? Sign up' : 'Have an account? Log in'}
          </button>
        </form>
        <ul className="auth-points">
          <li><Icon name="check" size={16} />Evidence from Hacker News, GitHub and Product Hunt</li>
          <li><Icon name="check" size={16} />Six scored dimensions with a GO / PIVOT / NO-GO verdict</li>
          <li><Icon name="check" size={16} />Challenge any claim and see what would change the result</li>
        </ul>
      </main>
    </div>
  );
}
