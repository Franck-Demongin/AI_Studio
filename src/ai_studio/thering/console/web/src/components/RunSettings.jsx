/**
 * Réglages de lancement d'un test — PRD-006/T03-T04.
 *
 * Champs partagés entre le Hero (tab Test vide) et la pop-up d'options de la
 * fiche Test : réveil (s), dry-run et durée dry-run (conditionnelle). Mêmes
 * identifiants et contraintes que l'ancien formulaire « Piloter ».
 */
export default function RunSettings({ form, onChange, disabled = false }) {
  const update = (patch) => onChange({ ...form, ...patch });
  return (
    <>
      <div className="form-row">
        <label htmlFor="wake-interval">réveil</label>
        <span className="field">
          <input
            id="wake-interval"
            type="number"
            min="0.01"
            step="0.01"
            value={form.wake_interval_s}
            disabled={disabled}
            onChange={(event) => update({ wake_interval_s: event.target.value })}
          />
          <span className="unit">s</span>
        </span>
      </div>
      <div className="form-section">
        <div className="form-row checkbox-row">
          <input
            id="dry-run"
            type="checkbox"
            checked={form.dry_run}
            disabled={disabled}
            onChange={(event) => update({ dry_run: event.target.checked })}
          />
          <label htmlFor="dry-run">dry-run</label>
        </div>
        {form.dry_run ? (
          <div className="form-row">
            <label htmlFor="dry-timebox">durée dry-run</label>
            <span className="field">
              <input
                id="dry-timebox"
                type="number"
                min="0.1"
                step="1"
                value={form.dry_run_timebox_s}
                disabled={disabled}
                onChange={(event) => update({ dry_run_timebox_s: event.target.value })}
              />
              <span className="unit">s</span>
            </span>
          </div>
        ) : null}
      </div>
    </>
  );
}
