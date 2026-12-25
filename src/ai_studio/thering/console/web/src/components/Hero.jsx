import { Play } from 'lucide-react';
import RunSettings from './RunSettings.jsx';
import Select from './Select.jsx';

/**
 * Hero du tab Test (point d'entrée du site) — PRD-006/T03.
 *
 * Affiché tant qu'aucun run n'est sélectionné/lancé : résume en 2–3 phrases
 * l'objectif de TheRing, propose le sélecteur de test, les réglages de
 * lancement (réveil, dry-run, durée dry-run) et le bouton `Lancer`.
 */
export default function Hero({
  form,
  onChange,
  scenarioOptions = [],
  running = false,
  onLaunch,
  onShowTest,
}) {
  return (
    <section className="hero" aria-label="Démarrer un test TheRing">
      <h2>TheRing</h2>
      <p className="hero-subtitle">Le ring des agents : ils débattent, tu observes.</p>
      <div className="hero-accent-line" aria-hidden="true" />
      <p className="hero-lead">
        TheRing orchestre des tests multi-agents : les agents collaborent dans un forum
        et une sandbox pendant que tu observes leur progression. Choisis un test, ajuste
        les réglages de lancement puis lance le run pour suivre son déroulement et son
        verdict.
      </p>
      <div className="hero-form">
        <div className="form-row">
          <label htmlFor="test-select">test</label>
          <Select
            id="test-select"
            value={form.test_id}
            disabled={running}
            onChange={(value) => onChange({ ...form, test_id: value })}
            options={scenarioOptions}
            ariaLabel="test"
            className="select-scenario"
          />
        </div>
        <RunSettings form={form} onChange={onChange} disabled={running} />
        <div className="form-actions">
          <button
            type="button"
            className="primary"
            onClick={onLaunch}
            disabled={!form.test_id || running}
          >
            <Play size={14} aria-hidden="true" /> Lancer
          </button>
          <button
            type="button"
            className="hero-show-test"
            onClick={onShowTest}
            disabled={!form.test_id || running}
          >
            Afficher le test
          </button>
        </div>
      </div>
    </section>
  );
}
