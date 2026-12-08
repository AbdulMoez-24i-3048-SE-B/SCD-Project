import { useEffect, useState } from 'react';
import Select from '../components/Select.jsx';
import { api } from '../api.js';
import { SkCard } from '../components/Skeleton.jsx';
import { CountUp } from '../components/viz.jsx';

const split = (s) => s.split(',').map((x) => x.trim()).filter(Boolean);

function Chips({ value }) {
  const items = split(value);
  if (items.length === 0) return null;
  return <div className="chips">{items.map((x) => <span key={x} className="chip">{x}</span>)}</div>;
}

const COMPUTE = { laptop: 'Laptop', free_gpu: 'Free GPU', paid: 'Paid cloud' };
const GOAL = { startup: 'Startup', portfolio: 'Portfolio', course_project: 'Course project' };

// What the scorers will see, redrawn as the form changes. The feasibility gate
// compares the size of an idea with the hours shown here.
function FitPanel({ p }) {
  const hours = Number(p.hours_per_week) || 0;
  const weeks = Math.min(Number(p.weeks_available) || 0, 104);
  const team = Math.min(Number(p.team_size) || 0, 10);
  const total = hours * weeks * team;
  const skills = split(p.skills);
  const interests = split(p.interests);
  return (
    <aside className="inspector fit" aria-label="profile summary">
      <p className="eyebrow">What the scorers see</p>
      <div className="fit-total">
        <b data-testid="fit-hours"><CountUp value={total} /></b>
        <span>hours available</span>
      </div>
      <p className="muted small">{hours} h a week, {weeks} weeks, team of {team}</p>
      <div className="weeks" role="img" aria-label={`${weeks} weeks at ${hours} hours a week`}>
        {Array.from({ length: weeks }).map((_, i) => (
          <i key={i} style={{ opacity: 0.25 + 0.75 * Math.min(hours / 40, 1), animationDelay: `${Math.min(i, 40) * 0.012}s` }} />
        ))}
      </div>
      <div className="team" aria-label={`team of ${team}`}>
        {Array.from({ length: team }).map((_, i) => (
          <svg key={i} viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="8" r="4" /><path d="M4 21c0-4.4 3.6-7 8-7s8 2.6 8 7" /></svg>
        ))}
      </div>
      <div className="fit-badges">
        <span className="chip">{COMPUTE[p.compute] || p.compute}</span>
        <span className="chip">{GOAL[p.goal] || p.goal}</span>
      </div>
      <p className="kv-h">Skills ({skills.length})</p>
      <div className="chips">{skills.map((x) => <span key={x} className="chip skill">{x}</span>)}</div>
      <p className="kv-h">Interests ({interests.length})</p>
      <div className="chips">{interests.map((x) => <span key={x} className="chip">{x}</span>)}</div>
      <p className="muted small fit-note">The feasibility gate compares the size of an idea with these hours. Learning value is scored against your goal.</p>
    </aside>
  );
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
      <main className="wide">
        {error ? <p className="error" role="alert">{error}</p> : <div className="workspace" aria-label="Loading profile"><SkCard height={520} lines={[30, 90, 30, 90, 30, 60, 30, 60]} /><SkCard height={420} lines={[40, 60, 90, 90, 50]} /></div>}
      </main>
    );
  }
  const set = (k) => (e) => setP({ ...p, [k]: e.target.value });
  return (
    <main className="wide">
      <header className="page-head">
        <p className="eyebrow">Profile</p>
        <h1>Your profile</h1>
        <p className="muted">Feasibility and fit are scored against this, so keep it honest.</p>
      </header>
      <div className="workspace">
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
            <label htmlFor="profile-compute">
              <span>Compute</span>
              <Select id="profile-compute" value={p.compute} onChange={set('compute')}>
                <option value="laptop">Laptop</option>
                <option value="free_gpu">Free GPU (Colab/Kaggle)</option>
                <option value="paid">Paid cloud</option>
              </Select>
            </label>
            <label htmlFor="profile-goal">
              <span>Goal</span>
              <Select id="profile-goal" value={p.goal} onChange={set('goal')}>
                <option value="startup">Startup</option>
                <option value="portfolio">Portfolio</option>
                <option value="course_project">Course project</option>
              </Select>
            </label>
          </div>
        </fieldset>
        {error && <p className="error" role="alert">{error}</p>}
        {saved && <p className="ok">{saved}</p>}
        <div className="form-foot end">
          <button type="submit">Save profile</button>
        </div>
      </form>
      <FitPanel p={p} />
      </div>
    </main>
  );
}
