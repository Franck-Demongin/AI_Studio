import {
  Brain,
  Check,
  ChevronDown,
  Cpu,
  Dices,
  Server,
  Thermometer,
  Wrench,
} from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { getJson, postJson } from '../api.js';
import Tooltip from './Tooltip.jsx';

const CAP_ICONS = [
  ['tools', Wrench, 'tools'],
  ['reasoning', Brain, 'raisonnement'],
  ['temperature', Thermometer, 'température'],
  ['seed', Dices, 'graine'],
];

function currentTitle(defaults) {
  const source =
    defaults.model_source === 'last_run'
      ? `Serveur : ${defaults.default_provider} · modèle par défaut (serveur éteint, dernier modèle observé) : ${defaults.default_model ?? '—'}`
      : `Serveur : ${defaults.default_provider} · modèle par défaut : ${
          defaults.default_model || 'chargé par le serveur'
        }`;
  const state =
    defaults.server_state === 'ready'
      ? ' · serveur prêt'
      : defaults.server_state === 'stopped'
        ? ' · serveur arrêté'
        : '';
  return source + state;
}

/**
 * Pastille serveur/modèle par défaut du header + menu popup deux colonnes
 * (providers / modèles avec icônes de capacités), PRD-026/TICKET-03.
 */
export default function ProviderMenu({ defaults, locked = false, onChanged }) {
  const [open, setOpen] = useState(false);
  const [providers, setProviders] = useState([]);
  const [providersError, setProvidersError] = useState('');
  const [selectedProvider, setSelectedProvider] = useState(
    defaults?.default_provider || '',
  );
  const [models, setModels] = useState([]);
  const [modelsError, setModelsError] = useState('');
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [actionError, setActionError] = useState('');
  const [confirm, setConfirm] = useState(null);
  const [loadingModel, setLoadingModel] = useState(null);
  const rootRef = useRef(null);

  useEffect(() => {
    setSelectedProvider(defaults?.default_provider || '');
  }, [defaults?.default_provider]);

  useEffect(() => {
    if (locked) setOpen(false);
  }, [locked]);

  useEffect(() => {
    if (!open) return undefined;
    let cancelled = false;
    setProvidersError('');
    getJson('/api/providers')
      .then((data) => {
        if (cancelled) return;
        setProviders(data?.providers || []);
        if (data?.error) setProvidersError(data.error);
      })
      .catch((err) => {
        if (!cancelled) setProvidersError(String(err));
      });
    return () => {
      cancelled = true;
    };
  }, [open]);

  useEffect(() => {
    if (!open || !selectedProvider) return undefined;
    let cancelled = false;
    setLoading(true);
    setModelsError('');
    setModels([]);
    getJson(`/api/providers/${encodeURIComponent(selectedProvider)}/models`)
      .then((data) => {
        if (cancelled) return;
        setModels(data?.models || []);
        setModelsError(data?.error || '');
        setLoading(false);
      })
      .catch((err) => {
        if (cancelled) return;
        setModelsError(String(err));
        setModels([]);
        setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [open, selectedProvider]);

  useEffect(() => {
    if (!open) return undefined;
    const onKey = (event) => {
      if (event.key === 'Escape') setOpen(false);
    };
    const onClick = (event) => {
      if (rootRef.current && !rootRef.current.contains(event.target)) {
        setOpen(false);
      }
    };
    document.addEventListener('keydown', onKey);
    document.addEventListener('mousedown', onClick);
    return () => {
      document.removeEventListener('keydown', onKey);
      document.removeEventListener('mousedown', onClick);
    };
  }, [open]);

  if (!defaults?.default_provider) return null;

  const chooseModel = async (
    modelId,
    confirmClose = false,
    providerId = selectedProvider,
  ) => {
    if (locked || submitting) return;
    setSubmitting(true);
    setActionError('');
    setLoadingModel({ provider: providerId, model: modelId });
    try {
      const updated = await postJson('/api/defaults', {
        provider: providerId,
        model: modelId,
        confirm_close_preexisting: confirmClose,
      });
      if (updated?.requires_confirmation && !confirmClose) {
        setConfirm({
          message: updated.message || 'Confirmation requise',
          provider: providerId,
          model: modelId,
        });
        return;
      }
      setConfirm(null);
      onChanged?.(updated);
      setOpen(false);
    } catch (err) {
      setConfirm(null);
      setActionError(String(err).replace(/^Error:\s*/, ''));
    } finally {
      setLoadingModel(null);
      setSubmitting(false);
    }
  };

  const current = defaults;
  const selectedModel = current.default_model;

  return (
    <div className="provider-menu" ref={rootRef}>
      <Tooltip
        content={
          locked
            ? 'Run en cours — paramètres verrouillés'
            : 'Changer le serveur et le modèle par défaut'
        }
      >
        <button
          type="button"
          className="provider-menu-toggle"
          onClick={() => setOpen((value) => !value)}
          disabled={locked}
          aria-label="Changer le serveur et le modèle par défaut"
          aria-expanded={open}
        >
          <span
            className="pill pill-default"
            role="status"
            aria-label={`Serveur ${current.default_provider}, modèle ${
              current.default_model || 'chargé par le serveur'
            }`}
          >
            {current.server_state ? (
              <Tooltip
                content={
                  current.server_state === 'ready' ? 'Serveur prêt' : 'Serveur arrêté'
                }
              >
                <span
                  role="img"
                  className={`server-dot ${current.server_state}`}
                  aria-label={
                    current.server_state === 'ready' ? 'Serveur prêt' : 'Serveur arrêté'
                  }
                />
              </Tooltip>
            ) : null}
            <Tooltip content={currentTitle(current)}>
              <span className="pill-info">
                <Server size={12} aria-hidden="true" />
                {current.default_provider}
                <span className="pill-sep">·</span>
                <Cpu size={12} aria-hidden="true" />
                {current.default_model || 'chargé par le serveur'}
              </span>
            </Tooltip>
          </span>
          <ChevronDown size={14} className="provider-menu-chevron" aria-hidden="true" />
        </button>
      </Tooltip>
      {open ? (
        <div
          className="provider-popup"
          role="dialog"
          aria-label="Provider et modèle par défaut"
        >
          {providersError ? (
            <div className="provider-error" role="alert">
              {providersError}
            </div>
          ) : null}
          <div className="provider-columns">
            <div className="provider-column">
              <h4>Providers</h4>
              <ul className="provider-list" aria-label="Providers">
                {providers.map((provider) => (
                  <li key={provider.id}>
                    <button
                      type="button"
                      className={`provider-option ${
                        provider.id === selectedProvider ? 'on' : ''
                      }`}
                      aria-pressed={provider.id === selectedProvider}
                      onClick={() => setSelectedProvider(provider.id)}
                    >
                      <span>{provider.id}</span>
                      <span className="provider-option-right">
                        {provider.is_default ? (
                          <span className="chip">défaut</span>
                        ) : null}
                        {provider.id === selectedProvider ? (
                          <Check
                            size={13}
                            className="provider-check"
                            aria-hidden="true"
                          />
                        ) : null}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            </div>
            <div className="provider-column">
              <h4>Modèles</h4>
              {loading ? <div className="dim">Chargement…</div> : null}
              {modelsError ? (
                <div className="provider-error" role="alert">
                  {modelsError}
                </div>
              ) : null}
              {actionError ? (
                <div className="provider-error" role="alert">
                  {actionError}
                </div>
              ) : null}
              <ul className="provider-list" aria-label="Modèles">
                {models.map((model) => {
                  const caps = model.capabilities || {};
                  const isCurrent =
                    selectedProvider === current.default_provider &&
                    model.id === selectedModel;
                  return (
                    <li key={model.id}>
                      <button
                        type="button"
                        className={`provider-model-option ${isCurrent ? 'on' : ''}`}
                        aria-pressed={isCurrent}
                        disabled={submitting}
                        onClick={() => chooseModel(model.id)}
                      >
                        <span className="provider-model-name">
                          {model.name || model.id}
                        </span>
                        <span className="cap-icons">
                          {CAP_ICONS.filter(([key]) => caps[key]).map(
                            ([key, Icon, label]) => (
                              <Tooltip key={key} content={label}>
                                <span
                                  className="cap-icon"
                                  role="img"
                                  aria-label={label}
                                >
                                  <Icon size={12} aria-hidden="true" />
                                </span>
                              </Tooltip>
                            ),
                          )}
                          {isCurrent ? (
                            <Check
                              size={13}
                              className="provider-check"
                              aria-hidden="true"
                            />
                          ) : null}
                        </span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            </div>
          </div>
        </div>
      ) : null}
      {confirm && !loadingModel ? (
        <div className="modal-overlay">
          <div
            className="modal"
            role="dialog"
            aria-modal="true"
            aria-label="Confirmation fermeture du serveur"
          >
            <p>{confirm.message}</p>
            <div className="modal-actions">
              <button
                type="button"
                onClick={() => setConfirm(null)}
                disabled={submitting}
              >
                Annuler
              </button>
              <button
                type="button"
                className="danger"
                disabled={submitting}
                onClick={() => chooseModel(confirm.model, true, confirm.provider)}
              >
                Fermer et utiliser
              </button>
            </div>
          </div>
        </div>
      ) : null}
      {loadingModel ? (
        <div className="modal-overlay">
          <div
            className="modal loading-modal"
            role="dialog"
            aria-modal="true"
            aria-busy="true"
            aria-label="Chargement du modèle"
          >
            <span className="spinner large" aria-hidden="true" />
            <div className="loading-modal-text">
              <p className="loading-modal-title">Chargement du modèle…</p>
              <p className="loading-modal-target">
                {loadingModel.provider} · {loadingModel.model}
              </p>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
