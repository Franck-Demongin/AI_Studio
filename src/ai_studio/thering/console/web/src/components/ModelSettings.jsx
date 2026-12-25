import { useEffect, useState } from 'react';
import { postJson } from '../api.js';
import { Brain, CircleCheck, Square } from '../icons.js';
import Select from './Select.jsx';
import Tooltip from './Tooltip.jsx';

function optionLabel(value) {
  if (value === 'off') return 'désactivé';
  if (value === 'on') return 'activé';
  return value;
}

/**
 * Section « Modèle » de la sidebar (sous Piloter, avant Run) — PRD-027/TICKET-04.
 * Reflète le modèle par défaut du Header et permet de régler le thinking.
 */
export default function ModelSettings({ defaults, locked = false, onChanged }) {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const [confirm, setConfirm] = useState(null);

  // biome-ignore lint/correctness/useExhaustiveDependencies: réinitialise l'erreur à chaque changement des réglages par défaut
  useEffect(() => {
    setError('');
  }, [
    defaults?.default_provider,
    defaults?.default_model,
    defaults?.effective_thinking,
    defaults?.default_thinking,
  ]);

  const thinking = defaults?.thinking || {};
  const values = Array.isArray(thinking.values) ? thinking.values : [];
  const reasoning = Boolean(thinking.supported);
  const selectable = reasoning && values.length > 0;
  const model = defaults?.default_model || '';
  const modelLabel = model || 'chargé par le serveur';
  // Le sélecteur ne propose que les valeurs déclarées par le modèle. La valeur
  // active est la surcharge persistée, sinon le défaut déclaré, sinon le défaut
  // effectif calculé par l'API (premier niveau non-off pour un modèle sans défaut).
  const configured =
    defaults?.default_thinking && values.includes(defaults.default_thinking)
      ? defaults.default_thinking
      : '';
  const effectiveRaw = defaults?.effective_thinking ?? thinking.default ?? null;
  const current =
    configured ||
    (effectiveRaw && values.includes(effectiveRaw) ? effectiveRaw : '') ||
    values[0] ||
    '';
  const canChange = Boolean(defaults?.default_provider && model && selectable);

  const submitThinking = async (value, confirmClose = false) => {
    if (!canChange || locked || pending) return;
    setPending(true);
    setError('');
    try {
      const updated = await postJson('/api/defaults', {
        provider: defaults.default_provider,
        model,
        thinking: value,
        ...(confirmClose ? { confirm_close_preexisting: true } : {}),
      });
      if (updated?.requires_confirmation && !confirmClose) {
        setConfirm({
          value,
          message: updated.message || 'Confirmation requise',
        });
        return;
      }
      setConfirm(null);
      onChanged?.(updated);
    } catch (err) {
      setConfirm(null);
      setError(String(err).replace(/^Error:\s*/, ''));
    } finally {
      setPending(false);
    }
  };

  const thinkingOptions = values.map((value) => ({
    value,
    label: optionLabel(value),
    icon: value === 'off' ? Square : value === 'on' ? CircleCheck : Brain,
  }));

  return (
    <section className="model-settings" aria-label="Options du modèle">
      <h2 className="sidebar-card-title">
        <Brain size={14} aria-hidden="true" /> Modèle
      </h2>
      <div className="model-scope dim">config globale courante (lancement)</div>
      <div className="model-current dim">
        {defaults?.default_provider || '—'} · {modelLabel}
      </div>
      <div className="form-row">
        <label htmlFor="model-thinking">thinking</label>
        {selectable ? (
          <Select
            id="model-thinking"
            value={current}
            disabled={locked || pending || !canChange}
            tooltip={
              locked
                ? 'Run en cours — paramètres verrouillés'
                : !model
                  ? 'Modèle non résolu — réglage indisponible'
                  : (thinking.source && `Source : ${thinking.source}`) || ''
            }
            onChange={(value) => submitThinking(value)}
            options={thinkingOptions}
            ariaLabel="thinking"
          />
        ) : (
          <Tooltip
            content={
              reasoning
                ? 'Raisonnement par défaut, aucun niveau déclaré par le modèle'
                : 'Thinking non supporté par le modèle'
            }
          >
            <span className="dim">{reasoning ? 'non réglable' : 'non supporté'}</span>
          </Tooltip>
        )}
      </div>
      {selectable ? (
        <div className="model-effective dim">
          effectif : {optionLabel(current)}
          {configured ? ' (surcharge)' : ' (défaut)'}
        </div>
      ) : null}
      {error ? (
        <div className="provider-error" role="alert">
          {error}
        </div>
      ) : null}
      {confirm ? (
        <div className="modal-overlay">
          <div
            className="modal"
            role="dialog"
            aria-modal="true"
            aria-label="Confirmation fermeture du serveur"
          >
            <p>{confirm.message}</p>
            <div className="modal-actions">
              <button type="button" onClick={() => setConfirm(null)} disabled={pending}>
                Annuler
              </button>
              <button
                type="button"
                className="danger"
                disabled={pending}
                onClick={() => submitThinking(confirm.value, true)}
              >
                Fermer et utiliser
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </section>
  );
}
