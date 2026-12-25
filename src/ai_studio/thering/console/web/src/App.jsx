import {
  Activity,
  FileText,
  Play,
  RefreshCw,
  Square,
  TriangleAlert,
} from 'lucide-react';
import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from 'react';
import { getJson, openRunStream, postJson } from './api.js';
import AgentPanel from './components/AgentPanel.jsx';
import DeselectTestButton from './components/DeselectTestButton.jsx';
import Hero from './components/Hero.jsx';
import ModelSettings from './components/ModelSettings.jsx';
import ProviderMenu from './components/ProviderMenu.jsx';
import RunHistory from './components/RunHistory.jsx';
import RunInfoBar from './components/RunInfoBar.jsx';
import RunSummaryCard from './components/RunSummaryCard.jsx';
import ScenarioDetail from './components/ScenarioDetail.jsx';
import Scene2D from './components/Scene2D.jsx';
import SidebarBottomBar from './components/SidebarBottomBar.jsx';
import SidebarPopover from './components/SidebarPopover.jsx';
import SidebarRunSection from './components/SidebarRunSection.jsx';
import TestSelectionBar from './components/TestSelectionBar.jsx';
import Tooltip from './components/Tooltip.jsx';
import { Brain, PanelLeftClose, PanelLeftOpen } from './icons.js';
import {
  formatLaunchElapsed,
  inferenceLabel,
  runInferenceSummary,
  short,
  shortName,
} from './lib.js';
import { readUiPrefs, writeUiPrefs } from './uiPrefs.js';
import { useWakeClock } from './useWakeClock.js';

const TABS = [
  ['test', 'Test'],
  ['console', 'Console'],
  ['scene', 'Scène'],
  ['timeline', 'Timeline'],
  ['forum', 'Forum'],
];

function useNarrowViewport() {
  const query = '(max-width: 900px)';
  const matches = () => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') {
      return false;
    }
    return window.matchMedia(query).matches;
  };
  const [narrow, setNarrow] = useState(matches);
  useEffect(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') {
      return undefined;
    }
    const media = window.matchMedia(query);
    const onChange = (event) => setNarrow(event.matches);
    setNarrow(media.matches);
    media.addEventListener?.('change', onChange);
    return () => media.removeEventListener?.('change', onChange);
  }, []);
  return narrow;
}

function LaunchingPanel({ launching }) {
  return (
    <div className="launching-panel" role="status" aria-live="polite">
      <span className="spinner large" aria-hidden="true" />
      <div>
        <div className="launching-title">
          {launching?.message || 'Démarrage en cours…'}
        </div>
        {launching?.elapsed_s != null ? (
          <div className="dim">{formatLaunchElapsed(launching.elapsed_s)} s</div>
        ) : null}
      </div>
    </div>
  );
}

export default function App() {
  const [scenarios, setScenarios] = useState([]);
  const [runs, setRuns] = useState([]);
  const [active, setActive] = useState(null);
  const [launching, setLaunching] = useState(null);
  const [defaults, setDefaults] = useState(null);
  const [selected, setSelected] = useState(null);
  const [detail, setDetail] = useState(null);
  const [view, setView] = useState(null);
  const [events, setEvents] = useState([]);
  const [forum, setForum] = useState([]);
  const [tab, setTab] = useState('test');
  const [heroVisible, setHeroVisible] = useState(true);
  const [booted, setBooted] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(
    () => readUiPrefs().sidebar.collapsed,
  );
  const [openPopover, setOpenPopover] = useState(null);
  const isNarrow = useNarrowViewport();
  const collapsed = sidebarCollapsed && !isNarrow;
  const modelAnchorRef = useRef(null);
  const runAnchorRef = useRef(null);
  const closePopover = useCallback(() => setOpenPopover(null), []);
  const [scenarioDetail, setScenarioDetail] = useState(null);
  const [scenarioLoading, setScenarioLoading] = useState(false);
  const [scenarioMissing, setScenarioMissing] = useState(false);
  const [error, setError] = useState('');
  const [live, setLive] = useState(false);
  const [form, setForm] = useState({
    test_id: '',
    dry_run: false,
    wake_interval_s: 1.0,
    dry_run_timebox_s: 10,
  });
  const closeStream = useRef(null);
  const selectedRef = useRef(null);

  const refresh = useCallback(async () => {
    try {
      const [nextScenarios, nextRuns, nextActive, nextDefaults] = await Promise.all([
        getJson('/api/scenarios'),
        getJson('/api/runs'),
        getJson('/api/active'),
        getJson('/api/defaults'),
      ]);
      setScenarios(nextScenarios);
      setRuns(nextRuns);
      setActive(nextActive);
      setDefaults(nextDefaults);
      // Le run sélectionné suit l'état frais (verdict, rapport, fin de course).
      setSelected((current) => {
        if (!current) return current;
        const fresh = nextRuns.find(
          (run) => run.test_id === current.test_id && run.run === current.run,
        );
        const next = fresh || current;
        selectedRef.current = next;
        return next;
      });
    } catch (err) {
      setError(String(err));
    } finally {
      setBooted(true);
    }
  }, []);

  useEffect(() => {
    selectedRef.current = selected;
  }, [selected]);

  useEffect(() => {
    refresh();
    return () => closeStream.current?.();
  }, [refresh]);

  // Provider/modèle par défaut : re-sonde périodique + au retour de focus (le serveur
  // local peut démarrer/s'arrêter hors action UI → « serveur éteint » ne doit pas rester
  // figé dans le header).
  useEffect(() => {
    const refreshDefaults = () => {
      getJson('/api/defaults')
        .then(setDefaults)
        .catch(() => {});
    };
    const timer = setInterval(refreshDefaults, 10000);
    window.addEventListener('focus', refreshDefaults);
    return () => {
      clearInterval(timer);
      window.removeEventListener('focus', refreshDefaults);
    };
  }, []);

  useEffect(() => {
    const testId = form.test_id;
    if (!testId) {
      setScenarioDetail(null);
      setScenarioMissing(false);
      setScenarioLoading(false);
      return undefined;
    }
    let cancelled = false;
    // On **vide** l'ancien détail avant le fetch : ne jamais laisser le scénario
    // précédent affiché pour un autre test (bug IRL « scénario inconnu »).
    setScenarioDetail(null);
    setScenarioMissing(false);
    setScenarioLoading(true);
    getJson(`/api/scenarios/${encodeURIComponent(testId)}`)
      .then((detail) => {
        if (!cancelled) {
          setScenarioDetail(detail);
          setScenarioLoading(false);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setScenarioDetail(null);
          setScenarioMissing(true);
          setScenarioLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [form.test_id]);

  const stopLive = useCallback(() => {
    closeStream.current?.();
    closeStream.current = null;
    setLive(false);
  }, []);

  // Fin de run : resynchronise l'état global (run actif, historique) et recharge le
  // rapport du run sélectionné s'il vient de se terminer (PRD-021/T27).
  const syncAfterRun = useCallback(
    async (target) => {
      await refresh();
      const current = selectedRef.current;
      if (!target || !current) return;
      if (current.test_id !== target.test_id || current.run !== target.run) return;
      try {
        const data = await getJson(
          `/api/runs/${encodeURIComponent(target.test_id)}/${encodeURIComponent(target.run)}`,
        );
        setDetail(data);
        setView(data.view);
        setEvents(data.events || []);
        setForum(data.forum || []);
      } catch {
        /* run disparu : rien à recharger */
      }
    },
    [refresh],
  );

  const openLive = useCallback(
    (target) => {
      stopLive();
      closeStream.current = openRunStream(
        target.test_id,
        target.run,
        (message) => {
          setLive(true);
          if (message.view) setView(message.view);
          if (message.forum) setForum(message.forum);
          if (message.event) setEvents((previous) => [...previous, message.event]);
        },
        () => {
          setLive(false);
          syncAfterRun(target);
        },
      );
    },
    [stopLive, syncAfterRun],
  );

  const selectRun = useCallback(
    async (run, autoLive = false) => {
      stopLive();
      selectedRef.current = run;
      setSelected(run);
      setHeroVisible(false);
      setForm((previous) => ({ ...previous, test_id: run.test_id }));
      setTab('console');
      setError('');
      try {
        const data = await getJson(
          `/api/runs/${encodeURIComponent(run.test_id)}/${encodeURIComponent(run.run)}`,
        );
        setDetail(data);
        setView(data.view);
        setEvents(data.events || []);
        setForum(data.forum || []);
        if (autoLive) openLive(run);
      } catch (err) {
        setError(String(err));
      }
    },
    [openLive, stopLive],
  );

  const startLive = () => {
    if (!active) return;
    if (
      selected &&
      selected.test_id === active.test_id &&
      selected.run === active.run
    ) {
      openLive(selected);
      return;
    }
    // Après un rechargement de page, aucun run n'est sélectionné mais un run
    // peut être encore actif : le bouton le sélectionne puis se rattache à lui.
    selectRun({ test_id: active.test_id, run: active.run }, true);
  };

  // Run encore actif au chargement/rechargement : pas d'écran d'accueil, on
  // revient directement sur Console, sélectionné et rattaché au flux live.
  useLayoutEffect(() => {
    if (!booted || !heroVisible || !active || selected || launching) return;
    const target = { test_id: active.test_id, run: active.run };
    setHeroVisible(false);
    selectRun(target, true);
  }, [booted, heroVisible, active, selected, launching, selectRun]);

  const launch = async () => {
    setError('');
    setHeroVisible(false);
    setLaunching({
      phase: 'starting',
      message: 'Lancement du run…',
      elapsed_s: 0,
    });
    // Le POST /api/runs attend la création du dossier de run (démarrage éventuel
    // du provider) : on sonde /api/launch en parallèle pour afficher la phase + timer.
    const poll = setInterval(async () => {
      try {
        const info = await getJson('/api/launch');
        if (info) setLaunching(info);
      } catch {
        /* la requête de lancement rapportera l'erreur */
      }
    }, 300);
    try {
      const result = await postJson('/api/runs', {
        test_id: form.test_id,
        dry_run: form.dry_run,
        wake_interval_s: Number(form.wake_interval_s),
        // Un dry-run est un smoke : on le borne court (surcharge de timebox).
        timebox_s: form.dry_run ? Number(form.dry_run_timebox_s) : null,
      });
      await refresh();
      if (result.run) {
        await selectRun({ test_id: result.test_id, run: result.run }, true);
      }
    } catch (err) {
      setError(String(err));
    } finally {
      clearInterval(poll);
      setLaunching(null);
    }
  };

  const stopRun = async () => {
    if (!active) return;
    const target = { test_id: active.test_id, run: active.run };
    setError('');
    try {
      await postJson(
        `/api/runs/${encodeURIComponent(active.test_id)}/${encodeURIComponent(active.run)}/stop`,
        {},
      );
      stopLive();
      await syncAfterRun(target);
    } catch (err) {
      setError(String(err));
    }
  };

  useEffect(() => {
    if (!collapsed) setOpenPopover(null);
  }, [collapsed]);

  const toggleSidebar = () => {
    setSidebarCollapsed((previous) => {
      const next = !previous;
      writeUiPrefs({ sidebar: { collapsed: next } });
      return next;
    });
  };

  // Le CLI peut se terminer seul (all_dead, timebox, tokens) : la console sonde l'état
  // actif et récupère la main dès que le run n'est plus en cours (PRD-021/T27).
  const activeKey = active ? `${active.test_id}/${active.run}` : null;
  // biome-ignore lint/correctness/useExhaustiveDependencies: activeKey encode déjà active.test_id/active.run
  useEffect(() => {
    if (!activeKey) return undefined;
    const target = { test_id: active.test_id, run: active.run };
    const timer = setInterval(async () => {
      let nextActive = null;
      try {
        nextActive = await getJson('/api/active');
      } catch {
        return;
      }
      if (nextActive) return;
      setActive(null);
      stopLive();
      await syncAfterRun(target);
    }, 1000);
    return () => clearInterval(timer);
  }, [activeKey, stopLive, syncAfterRun]);

  const agents = Object.entries(view?.agents || {});
  const agentEventCounts = useMemo(() => {
    const counts = {};
    for (const event of events) {
      const handle = event?.agent;
      if (typeof handle === 'string') {
        counts[handle] = (counts[handle] || 0) + 1;
      }
    }
    return counts;
  }, [events]);
  const agentSwitcherList = agents.map(([handle, agent]) => ({
    handle,
    role: agent.role || '',
    color: agent.color || '',
  }));
  // Libellé homogène : les noms courts font 10 caractères (« Scénario A ») ;
  // marge de 3 caractères puis ellipse (ex. « Scénario M_bl… »).
  const scenarioOptions = scenarios.map((scenario) => ({
    value: scenario.test_id,
    label: `${scenario.test_id} — ${short(shortName(scenario.name), 14)}`,
    icon: FileText,
    tooltip: scenario.question || '',
  }));
  if (
    form.test_id &&
    !scenarios.some((scenario) => scenario.test_id === form.test_id)
  ) {
    scenarioOptions.push({
      value: form.test_id,
      label: `${form.test_id} — scénario introuvable`,
      icon: TriangleAlert,
    });
  }
  const inferenceAgents = detail?.meta?.inference?.agents || {};
  const inferenceEntries = Object.entries(inferenceAgents);
  const selectedScenario = scenarios.find(
    (scenario) => scenario.test_id === selected?.test_id,
  );
  const replayMeta =
    selected && detail?.meta && detail.meta.test_id === selected.test_id
      ? detail.meta
      : null;
  const selectedInference = selected
    ? runInferenceSummary(
        selected.provider || selected.model || selected.inference
          ? selected
          : detail?.meta || selected,
      )
    : null;
  const runActive = Boolean(
    active &&
      selected &&
      active.test_id === selected.test_id &&
      active.run === selected.run,
  );
  // Le chrono du réveil dans l'onglet Console suit la même horloge que la Scène.
  const now = useWakeClock(
    agents.map(([, agent]) => agent),
    runActive && tab === 'console',
  );
  const running = Boolean(active) || Boolean(launching);
  const deselectTest = () => {
    if (running) return;
    setError('');
    stopLive();
    selectedRef.current = null;
    setSelected(null);
    setDetail(null);
    setView(null);
    setEvents([]);
    setForum([]);
    setScenarioDetail(null);
    setScenarioMissing(false);
    setScenarioLoading(false);
    setForm((previous) => ({ ...previous, test_id: '' }));
    setHeroVisible(true);
    setTab('test');
  };
  const testView = tab === 'test';
  const resolvingActive = Boolean(
    booted && heroVisible && active && !selected && !launching,
  );
  const heroMode = Boolean(booted && heroVisible && !selected && !launching && !active);
  const showToolbar = booted && !heroMode && !resolvingActive;
  const selectionBar = (
    <TestSelectionBar
      form={form}
      onChange={setForm}
      disabled={running}
      scenarioOptions={scenarioOptions}
    />
  );
  const historyView = tab === 'history';
  const headerTitle = 'TheRing';
  const headerSubtitle = historyView
    ? `${runs.length} run(s) — un run = une exécution d'un test`
    : testView
      ? scenarioDetail?.test_id || form.test_id || 'Console'
      : `${view?.subtitle || selected?.test_id || ''}${selected ? ` · ${selected.run}` : ''}` ||
        'Console';

  return (
    <div className="app">
      <header>
        <div>
          <h1>{headerTitle}</h1>
          <div className="dim">{headerSubtitle}</div>
        </div>
        <div className="head-right">
          <ProviderMenu defaults={defaults} locked={running} onChanged={setDefaults} />
        </div>
      </header>

      {error ? <div className="error">{error}</div> : null}

      <div className={`body ${collapsed ? 'sidebar-collapsed' : ''}`}>
        <aside className={`sidebar ${collapsed ? 'collapsed' : ''}`}>
          {!isNarrow ? (
            <div className="sidebar-head">
              <Tooltip
                content={
                  collapsed ? 'Déplier la barre latérale' : 'Replier la barre latérale'
                }
              >
                <button
                  type="button"
                  className="sidebar-toggle"
                  aria-label={
                    collapsed
                      ? 'Déplier la barre latérale'
                      : 'Replier la barre latérale'
                  }
                  aria-expanded={!collapsed}
                  onClick={toggleSidebar}
                >
                  {collapsed ? (
                    <PanelLeftOpen size={18} aria-hidden="true" />
                  ) : (
                    <PanelLeftClose size={18} aria-hidden="true" />
                  )}
                </button>
              </Tooltip>
            </div>
          ) : null}
          {collapsed ? (
            <nav className="sidebar-rail" aria-label="Actions rapides">
              <Tooltip content="Modèle">
                <button
                  ref={modelAnchorRef}
                  type="button"
                  className={`sidebar-icon-btn ${openPopover === 'model' ? 'on' : ''}`}
                  aria-label="Modèle"
                  aria-haspopup="dialog"
                  aria-expanded={openPopover === 'model'}
                  onClick={() =>
                    setOpenPopover((current) => (current === 'model' ? null : 'model'))
                  }
                >
                  <Brain size={18} aria-hidden="true" />
                </button>
              </Tooltip>
              <Tooltip content="Run">
                <button
                  ref={runAnchorRef}
                  type="button"
                  className={`sidebar-icon-btn ${openPopover === 'run' ? 'on' : ''}`}
                  aria-label="Run"
                  aria-haspopup="dialog"
                  aria-expanded={openPopover === 'run'}
                  onClick={() =>
                    setOpenPopover((current) => (current === 'run' ? null : 'run'))
                  }
                >
                  <Activity size={18} aria-hidden="true" />
                </button>
              </Tooltip>
            </nav>
          ) : null}
          <div className="sidebar-scroll">
            {!collapsed ? (
              <>
                {/* PRD-006/T04 : carte « Piloter » mise en commentaire (sans suppression) — le formulaire vit dans le Hero et la ligne d'options de la fiche Test.
            <section className="pilot">
              <h2>Piloter</h2>
              {running ? (
                <div className="pilot-locked dim">
                  {active
                    ? 'Run en cours — contrôles verrouillés (Arrêter pour débloquer).'
                    : 'Démarrage en cours — contrôles verrouillés.'}
                </div>
              ) : null}
              <div className="form-row">
                <label htmlFor="test-select">test</label>
                <Select
                  id="test-select"
                  value={form.test_id}
                  disabled={running}
                  onChange={(value) => setForm({ ...form, test_id: value })}
                  options={scenarioOptions}
                  ariaLabel="test"
                  className="select-scenario"
                />
              </div>
              <div className="form-row">
                <label htmlFor="wake-interval">réveil</label>
                <span className="field">
                  <input
                    id="wake-interval"
                    type="number"
                    min="0.01"
                    step="0.01"
                    value={form.wake_interval_s}
                    disabled={running}
                    onChange={(event) =>
                      setForm({ ...form, wake_interval_s: event.target.value })
                    }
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
                    disabled={running}
                    onChange={(event) =>
                      setForm({ ...form, dry_run: event.target.checked })
                    }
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
                        disabled={running}
                        onChange={(event) =>
                          setForm({ ...form, dry_run_timebox_s: event.target.value })
                        }
                      />
                      <span className="unit">s</span>
                    </span>
                  </div>
                ) : null}
              </div>
              <div className="form-actions">
                <button
                  type="button"
                  className="primary"
                  onClick={launch}
                  disabled={!form.test_id || running}
                >
                  <Play size={14} aria-hidden="true" /> Lancer
                </button>
                <button
                  type="button"
                  className="danger"
                  onClick={stopRun}
                  disabled={!active}
                >
                  <Square size={14} aria-hidden="true" /> Arrêter
                </button>
              </div>
              {launching ? (
                <div className="launch-status dim" role="status">
                  <Activity size={12} aria-hidden="true" />
                  {launching.message || 'Lancement…'}
                  {launching.elapsed_s != null
                    ? ` · ${formatLaunchElapsed(launching.elapsed_s)} s`
                    : ''}
                </div>
              ) : null}
            </section>

            */}

                <ModelSettings
                  defaults={defaults}
                  locked={running}
                  onChanged={setDefaults}
                />

                <SidebarRunSection
                  active={active}
                  selected={selected}
                  selectedScenario={selectedScenario}
                  selectedInference={selectedInference}
                />
              </>
            ) : null}
          </div>
          <SidebarBottomBar
            historyActive={historyView}
            onHistory={() => {
              setHeroVisible(false);
              setTab('history');
            }}
          />
          <SidebarPopover
            open={collapsed && openPopover === 'model'}
            anchorRef={modelAnchorRef}
            label="Modèle"
            onClose={closePopover}
          >
            <ModelSettings
              defaults={defaults}
              locked={running}
              onChanged={setDefaults}
            />
          </SidebarPopover>
          <SidebarPopover
            open={collapsed && openPopover === 'run'}
            anchorRef={runAnchorRef}
            label="Run"
            onClose={closePopover}
          >
            <SidebarRunSection
              active={active}
              selected={selected}
              selectedScenario={selectedScenario}
              selectedInference={selectedInference}
            />
          </SidebarPopover>
        </aside>

        <main>
          {showToolbar ? (
            <div className="toolbar">
              {TABS.map(([id, label]) => (
                <button
                  key={id}
                  type="button"
                  className={tab === id ? 'on' : ''}
                  onClick={() => {
                    if (id === 'test' && !form.test_id) setHeroVisible(true);
                    setTab(id);
                  }}
                >
                  {label}
                </button>
              ))}
              <span className="spacer" />
              {active ? (
                <Tooltip
                  content={
                    live
                      ? 'Flux déjà suivi en direct'
                      : 'Recharger le flux du run en cours (se rattacher au live)'
                  }
                >
                  <button type="button" onClick={startLive} disabled={live}>
                    <RefreshCw size={14} aria-hidden="true" /> Reload
                  </button>
                </Tooltip>
              ) : null}
              {!historyView ? (
                active ? (
                  <button type="button" className="run-switch danger" onClick={stopRun}>
                    <Square size={14} aria-hidden="true" /> Arrêter
                  </button>
                ) : (
                  <button
                    type="button"
                    className="run-switch primary"
                    onClick={launch}
                    disabled={!form.test_id || running}
                  >
                    {launching ? (
                      <span className="spinner" aria-hidden="true" />
                    ) : (
                      <Play size={14} aria-hidden="true" />
                    )}{' '}
                    Lancer
                  </button>
                )
              ) : null}
            </div>
          ) : null}

          <div
            className={`tab-content ${
              tab === 'scene' ? 'scene-pane' : tab === 'history' ? 'history-pane' : ''
            }`}
          >
            {tab === 'test' ? (
              !booted || resolvingActive ? (
                <div className="empty">Chargement…</div>
              ) : launching ? (
                <LaunchingPanel launching={launching} />
              ) : heroMode ? (
                <Hero
                  form={form}
                  onChange={setForm}
                  scenarioOptions={scenarioOptions}
                  running={running}
                  onLaunch={launch}
                  onShowTest={() => {
                    if (!form.test_id) return;
                    setHeroVisible(false);
                    setTab('test');
                  }}
                />
              ) : scenarioDetail ? (
                <ScenarioDetail
                  scenario={scenarioDetail}
                  runMeta={replayMeta}
                  controls={selectionBar}
                  onDeselect={deselectTest}
                  deselectDisabled={running}
                />
              ) : scenarioLoading ? (
                <div className="empty">Chargement de la fiche…</div>
              ) : form.test_id ? (
                <section className="scenario-detail">
                  <header className="scenario-head">
                    <div>
                      <div className="scenario-title-row">
                        <h2>{detail?.meta?.name || 'Scénario introuvable'}</h2>
                        <DeselectTestButton
                          disabled={running}
                          onDeselect={deselectTest}
                        />
                      </div>
                      <div className="dim">
                        {form.test_id} · {detail?.meta?.started_at || ''}
                      </div>
                    </div>
                    <span className="tag interrupted">définition introuvable</span>
                  </header>
                  {selectionBar}
                  <article className="card">
                    <h3>Fiche du run</h3>
                    <p className="dim">
                      La définition TOML de ce test n'est plus disponible. Voici les
                      métadonnées du run
                      {scenarioMissing ? ' (scénario introuvable)' : ''}.
                    </p>
                    <div className="kv">
                      <span className="dim">test</span>
                      <span>{form.test_id}</span>
                    </div>
                    <div className="kv">
                      <span className="dim">nom au moment du run</span>
                      <span>{detail?.meta?.name || '—'}</span>
                    </div>
                    <div className="kv">
                      <span className="dim">démarré</span>
                      <span>{detail?.meta?.started_at || '—'}</span>
                    </div>
                    <div className="kv">
                      <span className="dim">mode</span>
                      <span>{detail?.meta?.dry_run ? 'dry-run' : 'live'}</span>
                    </div>
                    <div className="kv">
                      <span className="dim">agents</span>
                      <span>{(detail?.meta?.agents || []).join(', ') || '—'}</span>
                    </div>
                    <div className="kv">
                      <span className="dim">inférence (run)</span>
                      <span>
                        {inferenceEntries.length > 0
                          ? inferenceEntries
                              .map(
                                ([handle, inf]) => `${handle}: ${inferenceLabel(inf)}`,
                              )
                              .join(' · ')
                          : detail?.meta?.model || '—'}
                      </span>
                    </div>
                    <div className="kv">
                      <span className="dim">exécution</span>
                      <span>{detail?.meta?.execution_mode || '—'}</span>
                    </div>
                    <div className="kv">
                      <span className="dim">bornes</span>
                      <span>
                        {detail?.meta?.bounds
                          ? `timebox ${detail.meta.bounds.timebox_s ?? '—'} s · tokens ${detail.meta.bounds.max_total_tokens ?? '—'}`
                          : '—'}
                      </span>
                    </div>
                    <div className="kv">
                      <span className="dim">max tokens / tour</span>
                      <span>{detail?.meta?.max_tokens_per_turn ?? '—'}</span>
                    </div>
                    <div className="kv">
                      <span className="dim">timeout requête</span>
                      <span>
                        {detail?.meta?.request_timeout_s != null
                          ? `${detail.meta.request_timeout_s} s`
                          : '—'}
                      </span>
                    </div>
                  </article>
                </section>
              ) : (
                <div className="empty">Sélectionne un test à lancer.</div>
              )
            ) : null}

            {tab === 'history' ? (
              <RunHistory
                runs={runs}
                scenarios={scenarios}
                selected={selected}
                active={active}
                onOpen={(run) => selectRun(run)}
                onLive={(run) => selectRun(run, true)}
                onStop={stopRun}
                onRefresh={refresh}
              />
            ) : null}

            {launching && tab !== 'test' && tab !== 'history' ? (
              <LaunchingPanel launching={launching} />
            ) : null}

            {!view && !launching && tab !== 'test' && tab !== 'history' ? (
              <div className="empty tab-empty">
                Aucun run à afficher — Sélectionne un test depuis l'onglet « Test » ou
                lance le test sélectionné en cliquant sur « Lancer ».
              </div>
            ) : null}

            {view && !launching && tab === 'console' ? (
              <>
                <RunInfoBar
                  variant="console"
                  meta={detail?.meta}
                  report={detail?.report}
                  scenario={scenarioDetail}
                  view={view}
                  events={events}
                  active={runActive}
                />
                <div className="agents">
                  {agents.map(([handle, agent]) => (
                    <AgentPanel
                      key={handle}
                      agent={agent}
                      live={runActive}
                      now={now}
                      testId={selected?.test_id || detail?.meta?.test_id || ''}
                      runName={selected?.run || ''}
                      historyRefreshKey={agentEventCounts[handle] || 0}
                      historyRefreshKeys={agentEventCounts}
                      agents={agentSwitcherList}
                    />
                  ))}
                </div>
                <RunSummaryCard
                  meta={detail?.meta}
                  report={detail?.report}
                  events={events}
                  active={runActive}
                />
              </>
            ) : null}

            {view && !launching && tab === 'scene' ? (
              <>
                <RunInfoBar
                  meta={detail?.meta}
                  report={detail?.report}
                  scenario={scenarioDetail}
                  view={view}
                  events={events}
                  active={runActive}
                />
                <div className="scene-body">
                  <Scene2D
                    view={view}
                    forum={forum}
                    active={runActive}
                    testId={selected?.test_id || detail?.meta?.test_id || ''}
                    runName={selected?.run || ''}
                    historyRefreshKeys={agentEventCounts}
                    agents={agentSwitcherList}
                  />
                </div>
              </>
            ) : null}

            {view && !launching && tab === 'timeline' ? (
              <>
                <RunInfoBar
                  meta={detail?.meta}
                  report={detail?.report}
                  scenario={scenarioDetail}
                  view={view}
                  events={events}
                  active={runActive}
                />
                <div className="timeline">
                  {events.slice(-400).map((event, index) => (
                    // biome-ignore lint/suspicious/noArrayIndexKey: journal d'événements append-only (ordre stable)
                    <div key={index} className="event">
                      <span className="dim">
                        {(event.ts || '').replace('T', ' ').slice(0, 19)}
                      </span>
                      <span className="name">
                        {event.agent ? `${event.agent} · ` : ''}
                        {event.event}
                      </span>
                      <span>
                        {short(
                          event.stopped_reason ||
                            event.name ||
                            event.cause ||
                            event.content ||
                            event.author ||
                            '',
                          140,
                        )}
                      </span>
                    </div>
                  ))}
                </div>
              </>
            ) : null}

            {view && !launching && tab === 'forum' ? (
              <>
                <RunInfoBar
                  meta={detail?.meta}
                  report={detail?.report}
                  scenario={scenarioDetail}
                  view={view}
                  events={events}
                  active={runActive}
                />
                <div className="forum">
                  {forum.map((message) => (
                    <div key={message.seq} className="message">
                      <span className="dim">[{message.seq}]</span>{' '}
                      <strong>{message.author}</strong> {message.content}
                    </div>
                  ))}
                </div>
              </>
            ) : null}
          </div>
        </main>
      </div>
    </div>
  );
}
