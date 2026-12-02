import { useEffect, useState } from 'react';
import { api } from '../api.js';

const split = (s) => s.split(',').map((x) => x.trim()).filter(Boolean);

export default function Profile() {
  const [p, setP] = useState(null);
  const [saved, setSaved] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    api('/profile')
      .then((d) => setP({ ...d, skills: d.skills.join(', '), interests: d.interests.join(', ') }))
      .catch((e) => setError(e.message));
  }, []);

  async function save(e) {
    e.preventDefault();
    setError(null);
    try {
      const d = await api('/profile', {
        method: 'PUT',
        body: {
          skills: split(p.skills),
          interests: split(p.interests),
          hours_per_week: Number(p.hours_per_week),
          weeks_available: Number(p.weeks_available),
          team_size: Number(p.team_size),
          compute: p.compute,
          goal: p.goal,
        },
      });
      setSaved(`Saved (profile version ${d.version}). New runs use it.`);
    } catch (err) {
      setError(err.message);
    }
  }

  if (!p) return <main><p>{error || 'Loading profile'}</p></main>;
  const set = (k) => (e) => setP({ ...p, [k]: e.target.value });
  return (
    <main className="narrow">
      <h1>Your profile</h1>
      <form className="card" onSubmit={save} aria-label="profile form">
        <label>Skills (comma separated)<input value={p.skills} onChange={set('skills')} /></label>
        <label>Interests (comma separated)<input value={p.interests} onChange={set('interests')} /></label>
        <div className="grid3">
          <label>Hours per week<input type="number" min="0" max="100" value={p.hours_per_week} onChange={set('hours_per_week')} /></label>
          <label>Weeks available<input type="number" min="1" max="104" value={p.weeks_available} onChange={set('weeks_available')} /></label>
          <label>Team size<input type="number" min="1" max="10" value={p.team_size} onChange={set('team_size')} /></label>
        </div>
        <div className="grid3">
          <label>
            Compute
            <select value={p.compute} onChange={set('compute')}>
              <option value="laptop">Laptop</option>
              <option value="free_gpu">Free GPU (Colab/Kaggle)</option>
              <option value="paid">Paid cloud</option>
            </select>
          </label>
          <label>
            Goal
            <select value={p.goal} onChange={set('goal')}>
              <option value="startup">Startup</option>
              <option value="portfolio">Portfolio</option>
              <option value="course_project">Course project</option>
            </select>
          </label>
        </div>
        {error && <p className="error" role="alert">{error}</p>}
        {saved && <p className="ok">{saved}</p>}
        <button type="submit">Save profile</button>
      </form>
    </main>
  );
}
