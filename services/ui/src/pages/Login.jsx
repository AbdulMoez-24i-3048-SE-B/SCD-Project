import { useState } from 'react';
import { api, setToken } from '../api.js';

export default function Login({ onLogin }) {
  const [mode, setMode] = useState('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState(null);

  async function submit(e) {
    e.preventDefault();
    setError(null);
    try {
      const res = await api(mode === 'login' ? '/auth/login' : '/auth/register', {
        method: 'POST',
        body: { email, password },
      });
      setToken(res.token);
      onLogin(mode === 'register');
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <main className="narrow">
      <h1>Idea Validator</h1>
      <p className="muted">Find a project idea that fits you, or check your own with evidence.</p>
      <form className="card" onSubmit={submit}>
        <label>Email<input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></label>
        <label>
          Password
          <input type="password" required minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} />
        </label>
        {error && <p className="error" role="alert">{error}</p>}
        <button type="submit">{mode === 'login' ? 'Log in' : 'Create account'}</button>
        <button type="button" className="link" onClick={() => setMode(mode === 'login' ? 'register' : 'login')}>
          {mode === 'login' ? 'No account yet? Sign up' : 'Have an account? Log in'}
        </button>
      </form>
    </main>
  );
}
