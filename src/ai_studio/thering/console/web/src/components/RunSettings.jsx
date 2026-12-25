import { Minus, Plus } from 'lucide-react';

function stepValue(raw, delta, min) {
  const parsed = Number.parseFloat(raw);
  const current = Number.isFinite(parsed) ? parsed : min;
  const next = Math.max(min, current + delta);
  return String(Math.round(next * 1000) / 1000);
}

/**
 * Réglages de lancement d'un test — PRD-006/T03-T04.
 *
 * Champs partagés entre le Hero (tab Test vide) et la pop-up d'options de la
 * fiche Test : réveil (s), dry-run et durée dry-run (conditionnelle). Mêmes
 * identifiants et contraintes que l'ancien formulaire « Piloter ». Les champs
 * numériques utilisent des boutons `−`/`+` stylés (flèches natives masquées).
 */
export default function RunSettings({ form, onChange, disabled = false }) {
  const update = (patch) => onChange({ ...form, ...patch });
  const wake = Number.parseFloat(form.wake_interval_s);
  const dryTimebox = Number.parseFloat(form.dry_run_timebox_s);
  return (
    <>
      <div className="form-row">
        <label htmlFor="wake-interval">réveil</label>
        <span className="field number-field">
          <button
            type="button"
            className="num-step"
            aria-label="Diminuer réveil"
            disabled={disabled || (Number.isFinite(wake) && wake <= 0.01)}
            onClick={() =>
              update({
                wake_interval_s: stepValue(form.wake_interval_s, -0.01, 0.01),
              })
            }
          >
            <Minus size={13} aria-hidden="true" />
          </button>
          <input
            id="wake-interval"
            type="number"
            min="0.01"
            step="0.01"
            value={form.wake_interval_s}
            disabled={disabled}
            onChange={(event) => update({ wake_interval_s: event.target.value })}
          />
          <button
            type="button"
            className="num-step"
            aria-label="Augmenter réveil"
            disabled={disabled}
            onClick={() =>
              update({
                wake_interval_s: stepValue(form.wake_interval_s, 0.01, 0.01),
              })
            }
          >
            <Plus size={13} aria-hidden="true" />
          </button>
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
            <span className="field number-field">
              <button
                type="button"
                className="num-step"
                aria-label="Diminuer durée dry-run"
                disabled={
                  disabled || (Number.isFinite(dryTimebox) && dryTimebox <= 0.1)
                }
                onClick={() =>
                  update({
                    dry_run_timebox_s: stepValue(form.dry_run_timebox_s, -1, 0.1),
                  })
                }
              >
                <Minus size={13} aria-hidden="true" />
              </button>
              <input
                id="dry-timebox"
                type="number"
                min="0.1"
                step="1"
                value={form.dry_run_timebox_s}
                disabled={disabled}
                onChange={(event) => update({ dry_run_timebox_s: event.target.value })}
              />
              <button
                type="button"
                className="num-step"
                aria-label="Augmenter durée dry-run"
                disabled={disabled}
                onClick={() =>
                  update({
                    dry_run_timebox_s: stepValue(form.dry_run_timebox_s, 1, 0.1),
                  })
                }
              >
                <Plus size={13} aria-hidden="true" />
              </button>
              <span className="unit">s</span>
            </span>
          </div>
        ) : null}
      </div>
    </>
  );
}
