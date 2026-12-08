import { fireEvent, render, screen } from '@testing-library/react';
import VerdictCard from '../components/VerdictCard.jsx';
import { goCard, thinCard } from './fixtures.js';

test('shows verdict, stability, gates, six scores with evidence links and weights', () => {
  render(<VerdictCard card={goCard} />);
  expect(screen.getByTestId('verdict')).toHaveTextContent('GO');
  expect(screen.getByTestId('verdict')).toHaveTextContent('BORDERLINE');
  expect(screen.getByText('70.5 / 100')).toBeInTheDocument();
  expect(screen.getByText('74%')).toBeInTheDocument();
  expect(document.querySelectorAll('table.scores tr')).toHaveLength(7);
  expect(screen.getAllByRole('link', { name: /reddit: Revision pain/ })[0]).toHaveAttribute('href', 'https://www.reddit.com/r/x/1');
  expect(screen.getByText(/1 of 14 runs changed the verdict/)).toBeInTheDocument();
  expect(screen.getByText(/feasibility weight -20%/)).toBeInTheDocument();
  expect(screen.getByText('Accepted')).toBeInTheDocument();
});

test('challenge and what-if buttons call back with the right arguments', () => {
  const onChallenge = vi.fn();
  const onWhatIf = vi.fn();
  render(<VerdictCard card={goCard} onChallenge={onChallenge} onWhatIf={onWhatIf} />);
  fireEvent.click(screen.getAllByRole('button', { name: 'Challenge' })[1]);
  expect(onChallenge).toHaveBeenCalledWith('competition', 'competition reason');
  fireEvent.click(screen.getByRole('button', { name: 'Apply as version 2' }));
  expect(onWhatIf).toHaveBeenCalledWith(0);
});

test('insufficient evidence says what was missing and does not guess', () => {
  render(<VerdictCard card={thinCard} onChallenge={vi.fn()} />);
  expect(screen.getByTestId('verdict')).toHaveTextContent('INSUFFICIENT EVIDENCE');
  expect(screen.getByTestId('missing')).toHaveTextContent('2 more independent source(s)');
  expect(screen.getByText('-')).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Challenge' })).not.toBeInTheDocument();
});

test('a PIVOT with an abstained dimension shows what was missing', () => {
  const card = { ...goCard, verdict: { ...goCard.verdict, verdict: 'PIVOT', missing: ['evidence for demand_pain'] } };
  render(<VerdictCard card={card} />);
  expect(screen.getByTestId('missing')).toHaveTextContent('evidence for demand_pain');
});
