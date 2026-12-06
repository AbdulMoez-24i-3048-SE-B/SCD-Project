import { useEffect, useState } from 'react';
import { api } from '../api.js';

const split = (s) => s.split(',').map((x) => x.trim()).filter(Boolean);

function Chips({ value }) {
  const items = split(value);
  if (items.length === 0) return null;
  return <div className="chips">{items.map((x) => <span key={x} className="chip">{x}</span>)}</div>;
}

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

  if (!p) {
    return (
      <main className="narrow">
        {error ? <p className="error" role="alert">{error}</p> : <div className="card skeleton" aria-label="Loading profile" />}
      </main>
    );
  }
  const set = (k) => (e) => setP({ ...p, [k]: e.target.value });
  return (
    <main className="narrow">
      <header className="page-head">
        <p className="eyebrow">Profile</p>
        <h1>Your profile</h1>
        <p className="muted">Feasibility and fit are scored against this, so keep it honest.</p>
      </header>
      <form className="card" onSubmit={save} aria-label="profile form">
        <fieldset>
          <legend>What you bring</legend>
          <label>Skills (comma separated)<input value={p.skills} onChange={set('skills')} /></label>
          <Chips value={p.skills} />
          <label>Interests (comma separated)<input value={p.interests} onChange={set('interests')} /></label>
          <Chips value={p.interests} />
        </fieldset>
        <fieldset>
          <legend>Time and team</legend>
          <div className="grid3">
            <label>Hours per week<input type="number" min="0" max="100" value={p.hours_per_week} onChange={set('hours_per_week')} /></label>
            <label>Weeks available<input type="number" min="1" max="104" value={p.weeks_available} onChange={set('weeks_available')} /></label>
            <label>Team size<input type="number" min="1" max="10" value={p.team_size} onChange={set('team_size')} /></label>
          </div>
        </fieldset>
        <fieldset>
          <legend>Setup</legend>
          <div className="grid2">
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
        </fieldset>
        {error && <p className="error" role="alert">{error}</p>}
        {saved && <p className="ok">{saved}</p>}
        <div className="form-foot end">
          <button type="submit">Save profile</button>
        </div>
      </form>
    </main>
  );
}
