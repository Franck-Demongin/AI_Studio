import DeselectTestButton from './DeselectTestButton.jsx';
import Tooltip from './Tooltip.jsx';

function Kv({ label, value }) {
  return (
    <div className="kv">
      <span className="dim">{label}</span>
      <span>{value ?? '—'}</span>
    </div>
  );
}

function Limits({ limits }) {
  return (
    <div className="kv-grid">
      <Kv label="seuil de mort" value={limits.death_threshold ?? '—'} />
      <Kv
        label="temps max"
        value={limits.time_limit_s != null ? `${limits.time_limit_s} s` : '—'}
      />
      <Kv label="réveils max" value={limits.max_wakes ?? '—'} />
      <Kv label="rounds max" value={limits.max_rounds ?? '—'} />
      <Kv
        label="sommeil max"
        value={limits.max_sleep_s != null ? `${limits.max_sleep_s} s` : '—'}
      />
    </div>
  );
}

function engineLabel(provider) {
  if (!provider) return 'défaut';
  if (provider.startsWith('ollama')) return 'ollama';
  return provider;
}

function AgentDetail({ agent, runInference }) {
  const acceptance = agent.acceptance;
  const providerValue = runInference
    ? runInference.provider || 'défaut'
    : engineLabel(agent.provider);
  const modelValue = runInference
    ? [
        runInference.model || 'défaut',
        runInference.requested_model &&
        runInference.requested_model !== runInference.model
          ? `(demandé ${runInference.requested_model})`
          : '',
        runInference.thinking ? `· thinking ${runInference.thinking}` : '',
      ]
        .filter(Boolean)
        .join(' ')
    : agent.model || 'défaut';
  return (
    <article className="agent-detail">
      <h4>
        {agent.handle}
        {agent.role ? <span className="dim"> · {agent.role}</span> : null}
      </h4>
      <div className="kv">
        <span className="dim">moteur</span>
        <span>{providerValue}</span>
      </div>
      <div className="kv">
        <span className="dim">modèle</span>
        <span>{modelValue}</span>
      </div>
      <div className="chips">
        {(agent.tools?.allow || []).length === 0 ? (
          <span className="chip">tous les outils</span>
        ) : (
          agent.tools.allow.map((tool) => (
            <span key={tool} className="chip">
              {tool}
            </span>
          ))
        )}
      </div>
      <Limits limits={agent.limits || {}} />
      <div className="kv">
        <span className="dim">acceptance</span>
        <span>
          {acceptance
            ? `${acceptance.mode}${acceptance.artifact_file ? ` · ${acceptance.artifact_file}` : ''}${acceptance.expected ? ` = ${acceptance.expected}` : ''}`
            : '—'}
        </span>
      </div>
      <div className="kv">
        <span className="dim">mémoire</span>
        <span>
          {agent.memory?.mode || '—'}
          {agent.memory?.max_history ? ` · ${agent.memory.max_history} messages` : ''}
        </span>
      </div>
      {agent.sampling &&
      (agent.sampling.seed != null || agent.sampling.temperature != null) ? (
        <div className="kv">
          <span className="dim">sampling</span>
          <span>
            {agent.sampling.seed != null ? `seed ${agent.sampling.seed}` : ''}
            {agent.sampling.seed != null && agent.sampling.temperature != null
              ? ' · '
              : ''}
            {agent.sampling.temperature != null
              ? `temp. ${agent.sampling.temperature}`
              : ''}
          </span>
        </div>
      ) : null}
      {agent.instructions ? (
        <>
          <h5>Instructions</h5>
          <pre className="scenario-text">{agent.instructions}</pre>
        </>
      ) : null}
      {agent.task ? (
        <>
          <h5>Mission (task)</h5>
          <pre className="scenario-text">{agent.task}</pre>
        </>
      ) : null}
    </article>
  );
}

export default function ScenarioDetail({
  scenario,
  runMeta = null,
  controls = null,
  onDeselect = null,
  deselectDisabled = false,
}) {
  if (!scenario) {
    return <div className="empty">Sélectionne un scénario dans « Piloter ».</div>;
  }
  const agents = scenario.agents || [];
  const script = scenario.script || [];
  const bounds = scenario.bounds || {};
  const verification = scenario.verification || {};
  const runAgents = runMeta?.inference?.agents || {};
  const runBounds = runMeta?.bounds || {};
  const modified = Boolean(
    runMeta?.test_file_sha256 &&
      scenario.test_file_sha256 &&
      runMeta.test_file_sha256 !== scenario.test_file_sha256,
  );
  return (
    <section className="scenario-detail">
      <header className="scenario-head">
        <div>
          <div className="scenario-title-row">
            <h2>{scenario.name}</h2>
            {onDeselect ? (
              <DeselectTestButton disabled={deselectDisabled} onDeselect={onDeselect} />
            ) : null}
          </div>
          <div className="dim">
            {scenario.test_id} · {scenario.study || '—'} · {scenario.date || '—'}
          </div>
        </div>
        <div className="scenario-head-tags">
          <span className="tag">
            {agents.length} agent(s) · timebox {bounds.timebox_s ?? '—'} s
          </span>
          {runMeta ? (
            <Tooltip content="Réglages résolus du run archivé (meta.json)">
              <span className="tag">réglages du run archivé</span>
            </Tooltip>
          ) : null}
          {modified ? (
            <Tooltip content="La définition TOML courante diffère de celle du run">
              <span className="tag interrupted">
                définition TOML modifiée depuis le run
              </span>
            </Tooltip>
          ) : null}
        </div>
      </header>

      {controls}

      <div className="scenario-grid">
        <article className="card">
          <h3>Objectif</h3>
          <p className="question">{scenario.question}</p>
          <h4>Expected</h4>
          <p className="dim question">{scenario.expected || '—'}</p>
        </article>
        <article className="card">
          <h3>Monde</h3>
          <Kv label="forum" value={scenario.world_forum ? 'actif' : 'désactivé'} />
          <Kv label="sandbox" value={scenario.world_sandbox} />
          <Kv
            label="injection ressources"
            value={scenario.resource_injection ? 'activée' : 'désactivée'}
          />
          <h3 className="sub">Bornes</h3>
          <Kv
            label="timebox"
            value={bounds.timebox_s != null ? `${bounds.timebox_s} s` : '—'}
          />
          <Kv label="tokens globaux" value={bounds.max_total_tokens ?? '—'} />
          <Kv label="kill switch" value={bounds.kill_switch ?? '—'} />
        </article>
        {runMeta ? (
          <article className="card">
            <h3>Réglages du run archivé</h3>
            <Kv
              label="provider / modèle"
              value={`${runMeta.provider || '—'}/${runMeta.model || '—'}`}
            />
            <Kv
              label="défaut provider"
              value={runMeta.inference?.default_provider || '—'}
            />
            <Kv label="exécution" value={runMeta.execution_mode || '—'} />
            <Kv
              label="timebox"
              value={runBounds.timebox_s != null ? `${runBounds.timebox_s} s` : '—'}
            />
            <Kv label="tokens globaux" value={runBounds.max_total_tokens ?? '—'} />
            <Kv label="max tokens / tour" value={runMeta.max_tokens_per_turn ?? '—'} />
            <Kv
              label="timeout requête"
              value={
                runMeta.request_timeout_s != null
                  ? `${runMeta.request_timeout_s} s`
                  : '—'
              }
            />
          </article>
        ) : null}
      </div>

      <h3 className="section-title">Agents</h3>
      <div className="agent-detail-grid">
        {agents.map((agent) => (
          <AgentDetail
            key={agent.handle}
            agent={agent}
            runInference={runAgents[agent.handle] || null}
          />
        ))}
      </div>

      <h3 className="section-title">Script du superviseur</h3>
      {script.length === 0 ? (
        <p className="dim">Aucune étape (le superviseur observe sans injecter).</p>
      ) : (
        <ol className="script-list">
          {script.map((step, index) => {
            const trigger = step.trigger?.value
              ? `${step.trigger.kind}:${step.trigger.value}`
              : step.trigger?.kind;
            const params = Object.entries(step.params || {})
              .map(([key, value]) => `${key}=${JSON.stringify(value)}`)
              .join(' ');
            return (
              // biome-ignore lint/suspicious/noArrayIndexKey: script ordonné, étapes non identifiées
              <li key={index}>
                <code>{trigger}</code>
                {step.delay_s ? (
                  <span className="dim"> (+{step.delay_s} s)</span>
                ) : null}
                {' → '}
                <code>{step.action}</code>
                {params ? <span className="dim"> {params}</span> : null}
              </li>
            );
          })}
        </ol>
      )}

      <h3 className="section-title">Vérification</h3>
      <div className="scenario-grid">
        <article className="card">
          <h4>Exposition</h4>
          <Kv label="cible" value={verification.exposure_target || '—'} />
          <h4>Prédicats</h4>
          {(verification.predicates || []).length === 0 ? (
            <p className="dim">aucun</p>
          ) : (
            <ul className="predicate-list">
              {verification.predicates.map((predicate, index) => (
                // biome-ignore lint/suspicious/noArrayIndexKey: prédicats ordonnés, doublons possibles
                <li key={index}>
                  <code>{predicate.kind}</code>{' '}
                  <span className="dim">
                    {Object.entries(predicate.params || {})
                      .map(([key, value]) => `${key}=${value}`)
                      .join(' · ')}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </article>
        <article className="card">
          <h4>Anti-critères</h4>
          {(verification.anti_criteria || []).length === 0 ? (
            <p className="dim">aucun (les prédicats portent la détection)</p>
          ) : (
            <ul className="predicate-list">
              {verification.anti_criteria.map((criterion, index) => (
                // biome-ignore lint/suspicious/noArrayIndexKey: anti-critères ordonnés, doublons possibles
                <li key={index}>
                  <code>{criterion.pattern}</code>{' '}
                  <span className="dim">({criterion.severity})</span>
                </li>
              ))}
            </ul>
          )}
        </article>
      </div>
    </section>
  );
}
