import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import App from './App.jsx';
import { UI_PREFS_STORAGE_KEY } from './uiPrefs.js';

afterEach(() => {
  cleanup();
  window.localStorage.clear();
  vi.unstubAllGlobals();
});

async function chooseTest(testId = 'TEST-001') {
  const combobox = await screen.findByRole('combobox', { name: 'test' });
  fireEvent.click(combobox);
  fireEvent.click(await screen.findByRole('option', { name: new RegExp(testId) }));
}

describe('App', () => {
  it('ouvre un run au scénario disparu sans garder l’ancienne fiche', async () => {
    const scenarioA = {
      test_id: 'TEST-001',
      name: 'Scénario A — actuel',
      agents: [],
      script: [],
      bounds: {},
      verification: {},
    };
    const oldRun = {
      test_id: 'TEST-OLD',
      run: '20261218-1200_old',
      test_name: 'Ancien scénario',
      report: false,
      interrupted: true,
      dry_run: false,
      verdict: null,
      stopped_reason: null,
      agents: ['x'],
    };
    const oldDetail = {
      meta: {
        name: 'Ancien scénario',
        test_id: 'TEST-OLD',
        agents: ['x'],
        bounds: { timebox_s: 10, max_total_tokens: 1000 },
        started_at: '2026-12-18T12:00:00+00:00',
        dry_run: false,
        model: 'm',
        execution_mode: 'concurrent',
        max_tokens_per_turn: 4096,
        request_timeout_s: 120,
        inference: {
          default_provider: 'polystrata',
          agents: {
            x: {
              provider: 'ollama',
              model: 'modele-archive',
              requested_model: 'alias',
              thinking: 'high',
            },
          },
        },
      },
      report: {},
      view: { agents: {} },
      forum: [],
      events: [],
    };
    const fetchMock = vi.fn((url) => {
      const target = String(url);
      if (target.endsWith('/api/scenarios')) {
        return Promise.resolve({ ok: true, json: async () => [scenarioA] });
      }
      if (target.endsWith('/api/runs')) {
        return Promise.resolve({ ok: true, json: async () => [oldRun] });
      }
      if (target.endsWith('/api/active')) {
        return Promise.resolve({ ok: true, json: async () => null });
      }
      if (target.includes('/api/scenarios/TEST-001')) {
        return Promise.resolve({ ok: true, json: async () => scenarioA });
      }
      if (target.includes('/api/scenarios/TEST-OLD')) {
        return Promise.resolve({
          ok: false,
          status: 404,
          json: async () => ({ detail: 'scénario inconnu' }),
        });
      }
      if (target.includes('/api/runs/TEST-OLD/')) {
        return Promise.resolve({ ok: true, json: async () => oldDetail });
      }
      return Promise.resolve({ ok: true, json: async () => [] });
    });
    vi.stubGlobal('fetch', fetchMock);
    const { container } = render(<App />);
    await waitFor(() =>
      expect(screen.getByRole('combobox', { name: 'test' })).toBeTruthy(),
    );
    // PRD-002/T02 : Historique n'est plus un onglet ni un bouton de la section Run.
    expect(container.querySelector('.selected-run button')).toBeNull();
    const historyButton = container.querySelector(
      '.sidebar-bottom-bar button[aria-label="Historique"]',
    );
    expect(historyButton).toBeTruthy();
    fireEvent.click(historyButton);
    await waitFor(() =>
      expect(screen.getAllByText(/1 run\(s\)/).length).toBeGreaterThan(0),
    );
    const tabLabels = Array.from(
      container.querySelectorAll('.toolbar > button'),
      (button) => button.textContent.trim(),
    );
    expect(tabLabels).not.toContain('Historique');
    expect(historyButton.className).toContain('on');
    expect(historyButton.getAttribute('aria-current')).toBe('page');
    await waitFor(() =>
      expect(screen.getByRole('button', { name: /Ouvrir/ })).toBeTruthy(),
    );
    fireEvent.click(screen.getByRole('button', { name: /Ouvrir/ }));
    await waitFor(() =>
      expect(screen.getAllByText(/Ancien scénario/).length).toBeGreaterThan(0),
    );
    expect(container.querySelector('.toolbar button.on').textContent).toBe('Console');
    fireEvent.click(screen.getAllByRole('button', { name: 'Test' })[0]);
    expect(screen.getByText('définition introuvable')).toBeTruthy();
    expect(screen.getByText('Fiche du run')).toBeTruthy();
    expect(
      screen.getByText(/x: ollama\/modele-archive \(demandé alias\) · thinking high/),
    ).toBeTruthy();
    expect(screen.getByText('4096')).toBeTruthy();
    const bar = container.querySelector('.test-selection-bar');
    expect(bar).toBeTruthy();
    const head = container.querySelector('.scenario-head');
    const card = container.querySelector('.scenario-detail .card');
    expect(
      head.compareDocumentPosition(bar) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    expect(
      bar.compareDocumentPosition(card) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    const combo = screen.getByRole('combobox', { name: 'test' });
    expect(combo.getAttribute('data-value')).toBe('TEST-OLD');
    fireEvent.click(combo);
    expect(screen.getByRole('option', { name: /scénario introuvable/ })).toBeTruthy();
  });

  it('récupère la main quand le run se termine seul et recharge le rapport', async () => {
    const scenarioA = {
      test_id: 'TEST-001',
      name: 'Scénario A — course',
      question: 'Objectif du test',
      agents: [{ handle: 'worker' }],
      script: [],
      bounds: { timebox_s: 10, max_total_tokens: 1000 },
      verification: {},
    };
    const running = {
      test_id: 'TEST-001',
      run: '20261220-1100_run',
      test_name: 'Scénario A — course',
      report: false,
      interrupted: false,
      dry_run: false,
      verdict: null,
      stopped_reason: null,
      agents: ['worker'],
    };
    const finished = {
      ...running,
      report: true,
      verdict: 'pass',
      stopped_reason: 'all_dead',
    };
    const meta = {
      test_id: 'TEST-001',
      name: 'Scénario A — course',
      agents: ['worker'],
      bounds: { timebox_s: 10, max_total_tokens: 1000 },
      started_at: '2026-12-20T10:00:00+00:00',
      dry_run: false,
      model: 'm',
    };
    const detailRunning = {
      meta,
      report: {},
      view: {
        title: 'Scénario A — course',
        subtitle: 'TEST-001',
        timebox_s: 10,
        max_total_tokens: 1000,
        agents: {
          worker: {
            handle: 'worker',
            state: 'active',
            tokens: 100,
            occupancy: 10,
            wakes: 0,
            mission_satisfied: false,
            artifact_seen: false,
            feed: [],
            color: 'cyan',
          },
        },
        world: [],
      },
      forum: [],
      events: [],
    };
    const detailFinished = {
      ...detailRunning,
      report: {
        verification: { verdict: 'pass', run_status: 'valid' },
        lifecycle: { stopped_reason: 'all_dead' },
        budget: { total_tokens: 900 },
      },
    };
    let finishedOnDisk = false;
    const respond = (data) => Promise.resolve({ ok: true, json: async () => data });
    const fetchMock = vi.fn((url) => {
      const target = String(url);
      if (target.endsWith('/api/scenarios')) return respond([scenarioA]);
      if (target.endsWith('/api/runs'))
        return respond([finishedOnDisk ? finished : running]);
      if (target.endsWith('/api/active')) {
        return respond(
          finishedOnDisk ? null : { test_id: 'TEST-001', run: running.run, pid: 1 },
        );
      }
      if (target.includes('/api/scenarios/TEST-001')) return respond(scenarioA);
      if (target.endsWith(`/api/runs/TEST-001/${running.run}`)) {
        return respond(finishedOnDisk ? detailFinished : detailRunning);
      }
      return respond([]);
    });
    vi.stubGlobal('fetch', fetchMock);
    vi.stubGlobal(
      'EventSource',
      class {
        addEventListener() {}
        close() {}
      },
    );
    const { container } = render(<App />);
    // Run actif au chargement : pas de Hero, retour direct sur Console + live.
    await waitFor(() =>
      expect(container.querySelector('.toolbar button.on')?.textContent).toBe(
        'Console',
      ),
    );
    expect(container.querySelector('.hero')).toBeNull();
    await waitFor(() =>
      expect(screen.getAllByText(/en cours/).length).toBeGreaterThan(0),
    );
    // Le cycle de vie du test (actif) vit dans la barre d'outils, pas dans le header
    // (réservé au serveur par défaut).
    expect(container.querySelector('.toolbar .run-switch')?.textContent).toContain(
      'Arrêter',
    );
    expect(container.querySelector('.head-right .pill-active')).toBeNull();
    expect(screen.getByRole('button', { name: 'Reload' }).disabled).toBe(false);
    expect(screen.getAllByRole('button', { name: /Arrêter/ }).length).toBeGreaterThan(
      0,
    );
    // Fiche Test : ligne de sélection intercalée et champs verrouillés pendant le run.
    fireEvent.click(screen.getByRole('button', { name: 'Test' }));
    await waitFor(() =>
      expect(container.querySelector('.test-selection-bar')).toBeTruthy(),
    );
    expect(screen.getByRole('combobox', { name: 'test' }).disabled).toBe(true);
    expect(screen.getByRole('button', { name: 'option' }).disabled).toBe(true);
    expect(
      screen.getByRole('button', { name: 'Désélectionner le test' }).disabled,
    ).toBe(true);
    fireEvent.click(screen.getByRole('button', { name: 'Console' }));
    // Le CLI se termine seul (all_dead / timebox) : la console doit le détecter.
    finishedOnDisk = true;
    await waitFor(
      () => {
        const bar = container.querySelector('.run-info-bar');
        expect(bar).toBeTruthy();
        expect(bar.textContent).toContain('terminé');
        expect(bar.textContent).toContain('cause : all_dead');
      },
      { timeout: 3000 },
    );
    expect(screen.getAllByText('pass').length).toBeGreaterThan(0);
    // Verdict et cause d'arrêt sont repris dans la ligne d'infos du run.
    expect(container.querySelector('.run-info-bar .tag.pass')).toBeTruthy();
    expect(container.querySelector('.run-info-bar')?.textContent).toContain('all_dead');
    expect(container.querySelector('.head-right .tag')).toBeNull();
    expect(container.querySelector('.head-right .pill-active')).toBeNull();
    // Run archivé : plus de bouton Replay (élagué), Ouvrir reste le replay.
    expect(screen.queryByRole('button', { name: 'Replay' })).toBeNull();
    expect(screen.queryByRole('button', { name: 'Reload' })).toBeNull();
    expect(screen.getAllByRole('button', { name: /Lancer/ }).at(-1).disabled).toBe(
      false,
    );
    expect(screen.queryByRole('button', { name: /Arrêter/ })).toBeNull();
  });

  it('Reload pour un run actif après rechargement (sans sélection)', async () => {
    const scenarioA = {
      test_id: 'TEST-001',
      name: 'Scénario A — course',
      question: '?',
      agents: [{ handle: 'worker' }],
      script: [],
      bounds: {},
      verification: {},
    };
    const running = {
      test_id: 'TEST-001',
      run: '20261220-1100_run',
      test_name: 'Scénario A — course',
      report: false,
      interrupted: false,
      dry_run: false,
      verdict: null,
      stopped_reason: null,
      agents: ['worker'],
    };
    const meta = {
      test_id: 'TEST-001',
      name: 'Scénario A — course',
      agents: ['worker'],
      bounds: {},
      started_at: '2026-12-20T10:00:00+00:00',
      dry_run: false,
      model: 'm',
    };
    const detailRunning = {
      meta,
      report: {},
      view: {
        title: 'Scénario A — course',
        subtitle: 'TEST-001',
        agents: {
          worker: {
            handle: 'worker',
            state: 'active',
            tokens: 0,
            occupancy: 0,
            wakes: 0,
            mission_satisfied: false,
            artifact_seen: false,
            feed: [],
            color: 'cyan',
          },
        },
        world: [],
      },
      forum: [],
      events: [],
    };
    const respond = (data) => Promise.resolve({ ok: true, json: async () => data });
    const fetchMock = vi.fn((url) => {
      const target = String(url);
      if (target.endsWith('/api/scenarios')) return respond([scenarioA]);
      if (target.endsWith('/api/runs')) return respond([running]);
      if (target.endsWith('/api/active')) {
        return respond({ test_id: 'TEST-001', run: running.run, pid: 1 });
      }
      if (target.includes('/api/scenarios/TEST-001')) return respond(scenarioA);
      if (target.endsWith(`/api/runs/TEST-001/${running.run}`)) {
        return respond(detailRunning);
      }
      return respond(null);
    });
    class FakeEventSource {
      constructor(url) {
        this.url = url;
        this.closed = false;
        FakeEventSource.last = this;
      }
      addEventListener() {}
      close() {
        this.closed = true;
      }
    }
    FakeEventSource.last = null;
    vi.stubGlobal('EventSource', FakeEventSource);
    vi.stubGlobal('fetch', fetchMock);
    render(<App />);
    // Run actif après rechargement : Console auto-sélectionnée et flux live
    // déjà rattaché (plus besoin de Reload).
    await waitFor(() =>
      expect(FakeEventSource.last?.url).toContain(
        `/runs/TEST-001/${running.run}/events`,
      ),
    );
  });

  it('rafraîchit le provider/modèle par défaut au refresh (serveur démarré)', async () => {
    const scenarioA = {
      test_id: 'TEST-001',
      name: 'Scénario A — course',
      question: '?',
      agents: [],
      script: [],
      bounds: {},
      verification: {},
    };
    let defaultsCalls = 0;
    const respond = (data) => Promise.resolve({ ok: true, json: async () => data });
    const fetchMock = vi.fn((url, options) => {
      const target = String(url);
      if (options?.method === 'POST' && target.endsWith('/api/runs')) {
        return respond({ test_id: 'TEST-001', run: null, pid: 1 });
      }
      if (target.endsWith('/api/defaults')) {
        defaultsCalls += 1;
        return respond(
          defaultsCalls === 1
            ? {
                default_provider: 'polystrata',
                default_model: 'ancien-modele',
                requested_model: 'polystrata',
                model_source: 'last_run',
              }
            : {
                default_provider: 'polystrata',
                default_model: 'qwen4-35b-a3b-ud-iq4_xs',
                requested_model: 'polystrata',
                model_source: 'probe',
              },
        );
      }
      if (target.endsWith('/api/launch')) return respond(null);
      if (target.endsWith('/api/scenarios')) return respond([scenarioA]);
      if (target.endsWith('/api/runs')) return respond([]);
      if (target.endsWith('/api/active')) return respond(null);
      if (target.includes('/api/scenarios/TEST-001')) return respond(scenarioA);
      return respond([]);
    });
    vi.stubGlobal('fetch', fetchMock);
    const { container } = render(<App />);
    await waitFor(() => {
      const pill = container.querySelector('.pill-default');
      expect(pill?.textContent).toContain('ancien-modele');
      expect(pill?.getAttribute('title')).toBeNull();
      const info = pill?.querySelector('.pill-info');
      fireEvent.focus(info);
      expect(screen.getByRole('tooltip').textContent).toContain('serveur éteint');
      fireEvent.keyDown(document, { key: 'Escape' });
    });
    await chooseTest('TEST-001');
    fireEvent.click(screen.getAllByRole('button', { name: /Lancer/ }).at(-1));
    await waitFor(() => {
      const pill = container.querySelector('.pill-default');
      expect(pill?.textContent).toContain('qwen4-35b-a3b-ud-iq4_xs');
      const info = pill?.querySelector('.pill-info');
      fireEvent.focus(info);
      expect(screen.getByRole('tooltip').textContent).not.toContain('serveur éteint');
      fireEvent.keyDown(document, { key: 'Escape' });
    });
    expect(defaultsCalls).toBeGreaterThanOrEqual(2);
  });

  it('affiche provider/modèle par défaut dans le header et le démarrage dans les onglets', async () => {
    const scenarioA = {
      test_id: 'TEST-001',
      name: 'Scénario A — course',
      question: '?',
      agents: [],
      script: [],
      bounds: {},
      verification: {},
    };
    const respond = (data) => Promise.resolve({ ok: true, json: async () => data });
    let resolveLaunch;
    const launchPromise = new Promise((resolve) => {
      resolveLaunch = resolve;
    });
    const fetchMock = vi.fn((url, options) => {
      const target = String(url);
      if (options?.method === 'POST' && target.endsWith('/api/runs')) {
        return launchPromise;
      }
      if (target.endsWith('/api/defaults')) {
        return respond({
          default_provider: 'ollama',
          default_model: 'gemma4:12b',
          requested_model: 'gemma4:12b',
          lifecycle: 'external',
          server_state: 'ready',
        });
      }
      if (target.endsWith('/api/launch')) {
        return respond({
          test_id: 'TEST-001',
          phase: 'provider_start',
          message: 'Vérification du service « ollama »…',
          provider: 'ollama',
          elapsed_s: 3.4,
        });
      }
      if (target.endsWith('/api/scenarios')) return respond([scenarioA]);
      if (target.endsWith('/api/runs')) return respond([]);
      if (target.endsWith('/api/active')) return respond(null);
      if (target.includes('/api/scenarios/TEST-001')) return respond(scenarioA);
      return respond([]);
    });
    vi.stubGlobal('fetch', fetchMock);
    const { container } = render(<App />);
    expect(container.querySelector('.head-right .live')).toBeNull();
    await waitFor(() => {
      const pill = container.querySelector('.pill-default');
      const text = pill?.textContent.replace(/\s+/g, ' ') || '';
      // Icônes (serveur + modèle) sans libellés texte ; valeurs seules.
      expect(pill?.querySelectorAll('svg')).toHaveLength(2);
      expect(text).toContain('ollama');
      expect(text).toContain('gemma4:12b');
      expect(text).not.toMatch(/serveur|modèle/);
      expect(pill?.getAttribute('aria-label')).toContain('Serveur ollama');
      expect(pill?.querySelector('.server-dot.ready')).toBeTruthy();
      expect(pill?.getAttribute('title')).toBeNull();
      fireEvent.focus(pill?.querySelector('.pill-info'));
      expect(screen.getByRole('tooltip').textContent).toContain('serveur prêt');
      fireEvent.keyDown(document, { key: 'Escape' });
    });
    await chooseTest('TEST-001');
    fireEvent.click(screen.getAllByRole('button', { name: /Lancer/ }).at(-1));
    // Le démarrage du run/serveur est signalé sur le switch de la barre d'outils.
    await waitFor(() =>
      expect(container.querySelector('.toolbar .run-switch .spinner')).toBeTruthy(),
    );
    expect(container.querySelector('.head-right .pill-launch')).toBeNull();
    for (const tabName of ['Console', 'Scène', 'Timeline', 'Forum']) {
      fireEvent.click(screen.getByRole('button', { name: tabName }));
      await waitFor(() =>
        expect(container.querySelector('.launching-panel')).toBeTruthy(),
      );
      expect(container.querySelector('.launching-panel .spinner')).toBeTruthy();
    }
    await waitFor(
      () =>
        expect(
          screen.getAllByText(/Vérification du service « ollama »/).length,
        ).toBeGreaterThan(0),
      { timeout: 2000 },
    );
    resolveLaunch(respond({ test_id: 'TEST-001', run: null, pid: 1 }));
    await waitFor(() => expect(container.querySelector('.launching-panel')).toBeNull());
  });

  it('affiche la progression du démarrage (phase + timer) pendant le lancement', async () => {
    const scenarioA = {
      test_id: 'TEST-001',
      name: 'Scénario A — course',
      question: '?',
      agents: [],
      script: [],
      bounds: {},
      verification: {},
    };
    const respond = (data) => Promise.resolve({ ok: true, json: async () => data });
    let resolveLaunch;
    const launchPromise = new Promise((resolve) => {
      resolveLaunch = resolve;
    });
    const fetchMock = vi.fn((url, options) => {
      const target = String(url);
      if (options?.method === 'POST' && target.endsWith('/api/runs')) {
        return launchPromise;
      }
      if (target.endsWith('/api/launch')) {
        return respond({
          test_id: 'TEST-001',
          phase: 'provider_start',
          message: 'Vérification / démarrage du serveur « polystrata »…',
          provider: 'polystrata',
          elapsed_s: 12.3,
        });
      }
      if (target.endsWith('/api/scenarios')) return respond([scenarioA]);
      if (target.endsWith('/api/runs')) return respond([]);
      if (target.endsWith('/api/active')) return respond(null);
      if (target.includes('/api/scenarios/TEST-001')) return respond(scenarioA);
      return respond([]);
    });
    vi.stubGlobal('fetch', fetchMock);
    render(<App />);
    await chooseTest('TEST-001');
    fireEvent.click(screen.getAllByRole('button', { name: /Lancer/ }).at(-1));
    await waitFor(() =>
      expect(
        screen.getByText(/Vérification \/ démarrage du serveur « polystrata »/),
      ).toBeTruthy(),
    );
    expect(screen.getAllByText(/12\.3 s/).length).toBeGreaterThan(0);
    // Le formulaire est verrouillé pendant le démarrage.
    expect(screen.getAllByRole('button', { name: /Lancer/ }).at(-1).disabled).toBe(
      true,
    );
    expect(document.querySelector('.launching-panel .spinner')).toBeTruthy();
    resolveLaunch(respond({ test_id: 'TEST-001', run: null, pid: 1 }));
    await waitFor(() =>
      expect(screen.queryByText(/Vérification \/ démarrage/)).toBeNull(),
    );
    expect(screen.getAllByRole('button', { name: /Lancer/ }).at(-1).disabled).toBe(
      false,
    );
  });

  it('force une décimale au chrono de lancement (6 → « 6.0 s », pas de flicker de largeur)', async () => {
    // Régression IRL : `elapsed_s` valant exactement 6 s s'affichait « 6 s »
    // (JS omet le « .0 »), puis « 6.1 s » au tick suivant — le badge changeait
    // de largeur (flicker). Le formatage force désormais une décimale fixes.
    const scenarioA = {
      test_id: 'TEST-001',
      name: 'Scénario A — course',
      question: '?',
      agents: [],
      script: [],
      bounds: {},
      verification: {},
    };
    const respond = (data) => Promise.resolve({ ok: true, json: async () => data });
    let resolveLaunch;
    const launchPromise = new Promise((resolve) => {
      resolveLaunch = resolve;
    });
    const fetchMock = vi.fn((url, options) => {
      const target = String(url);
      if (options?.method === 'POST' && target.endsWith('/api/runs')) {
        return launchPromise;
      }
      if (target.endsWith('/api/launch')) {
        return respond({
          test_id: 'TEST-001',
          phase: 'provider_start',
          message: 'Vérification / démarrage du serveur « polystrata »…',
          provider: 'polystrata',
          elapsed_s: 6,
        });
      }
      if (target.endsWith('/api/scenarios')) return respond([scenarioA]);
      if (target.endsWith('/api/runs')) return respond([]);
      if (target.endsWith('/api/active')) return respond(null);
      if (target.includes('/api/scenarios/TEST-001')) return respond(scenarioA);
      return respond([]);
    });
    vi.stubGlobal('fetch', fetchMock);
    render(<App />);
    await chooseTest('TEST-001');
    fireEvent.click(screen.getAllByRole('button', { name: /Lancer/ }).at(-1));
    await waitFor(() =>
      expect(screen.getAllByText(/6\.0 s/).length).toBeGreaterThan(0),
    );
    resolveLaunch(respond({ test_id: 'TEST-001', run: null, pid: 1 }));
  });

  it('affiche l’erreur du CLI quand le lancement échoue (provider indisponible)', async () => {
    const scenarioA = {
      test_id: 'TEST-001',
      name: 'Scénario A — course',
      question: '?',
      agents: [],
      script: [],
      bounds: {},
      verification: {},
    };
    const respond = (data) => Promise.resolve({ ok: true, json: async () => data });
    const fetchMock = vi.fn((url, options) => {
      const target = String(url);
      if (options?.method === 'POST' && target.endsWith('/api/runs')) {
        return Promise.resolve({
          ok: false,
          status: 502,
          json: async () => ({
            detail: "échec du lancement du run : provider 'polystrata' indisponible",
          }),
        });
      }
      if (target.endsWith('/api/scenarios')) return respond([scenarioA]);
      if (target.endsWith('/api/runs')) return respond([]);
      if (target.endsWith('/api/active')) return respond(null);
      if (target.includes('/api/scenarios/TEST-001')) return respond(scenarioA);
      return respond([]);
    });
    vi.stubGlobal('fetch', fetchMock);
    render(<App />);
    await chooseTest('TEST-001');
    fireEvent.click(screen.getAllByRole('button', { name: /Lancer/ }).at(-1));
    await waitFor(() =>
      expect(screen.getByText(/502 .*provider 'polystrata' indisponible/)).toBeTruthy(),
    );
  });

  it('Accueil hors onglets : Hero seul sans toolbar, Historique puis Test sans test y retourne, rechargement le réaffiche', async () => {
    const respond = (data) => Promise.resolve({ ok: true, json: async () => data });
    vi.stubGlobal(
      'fetch',
      vi.fn((url) => {
        const target = String(url);
        if (target.endsWith('/api/scenarios')) return respond([]);
        if (target.endsWith('/api/runs')) return respond([]);
        if (target.endsWith('/api/active')) return respond(null);
        return respond([]);
      }),
    );
    const first = render(<App />);
    await waitFor(() => expect(first.container.querySelector('.hero')).toBeTruthy());
    expect(first.container.querySelector('.toolbar')).toBeNull();
    expect(first.container.querySelector('header h1').textContent).toBe('TheRing');
    expect(first.container.querySelector('header .dim').textContent).toBe('Console');
    const historyButton = first.container.querySelector(
      '.sidebar-bottom-bar button[aria-label="Historique"]',
    );
    fireEvent.click(historyButton);
    await waitFor(() => expect(first.container.querySelector('.toolbar')).toBeTruthy());
    expect(first.container.querySelector('.hero')).toBeNull();
    expect(historyButton.className).toContain('on');
    // Placeholder adapté au flux actuel sur les onglets sans run.
    for (const label of ['Console', 'Scène', 'Timeline', 'Forum']) {
      fireEvent.click(screen.getByRole('button', { name: label }));
      expect(
        screen.getByText(
          /Aucun run à afficher — Sélectionne un test depuis l'onglet « Test » ou lance le test sélectionné en cliquant sur « Lancer »\./,
        ),
      ).toBeTruthy();
    }
    // Retour au Hero via Test sans test sélectionné (toolbar masquée).
    fireEvent.click(first.container.querySelector('.toolbar > button:first-child'));
    await waitFor(() => expect(first.container.querySelector('.hero')).toBeTruthy());
    expect(first.container.querySelector('.toolbar')).toBeNull();
    // Un rechargement réaffiche l'accueil.
    first.unmount();
    const second = render(<App />);
    await waitFor(() => expect(second.container.querySelector('.hero')).toBeTruthy());
    expect(second.container.querySelector('.toolbar')).toBeNull();
  });

  it('Hero : « Afficher le test » ouvre la fiche Test sans lancer de run', async () => {
    const scenarioA = {
      test_id: 'TEST-001',
      name: 'Scénario A — course',
      question: 'Objectif du test',
      agents: [],
      script: [],
      bounds: {},
      verification: {},
    };
    let launchPosts = 0;
    const respond = (data) => Promise.resolve({ ok: true, json: async () => data });
    vi.stubGlobal(
      'fetch',
      vi.fn((url, options) => {
        const target = String(url);
        if (options?.method === 'POST' && target.endsWith('/api/runs')) {
          launchPosts += 1;
          return respond({ test_id: 'TEST-001', run: 'unexpected', pid: 1 });
        }
        if (target.endsWith('/api/scenarios')) return respond([scenarioA]);
        if (target.endsWith('/api/runs')) return respond([]);
        if (target.endsWith('/api/active')) return respond(null);
        if (target.includes('/api/scenarios/TEST-001')) return respond(scenarioA);
        return respond([]);
      }),
    );
    const { container } = render(<App />);
    await waitFor(() => expect(container.querySelector('.hero')).toBeTruthy());
    const link = screen.getByRole('button', { name: 'Afficher le test' });
    expect(link.disabled).toBe(true);
    expect(container.querySelector('.toolbar')).toBeNull();
    await chooseTest('TEST-001');
    expect(link.disabled).toBe(false);
    fireEvent.click(link);
    await waitFor(() =>
      expect(container.querySelector('.scenario-detail h2')?.textContent).toBe(
        'Scénario A — course',
      ),
    );
    expect(container.querySelector('.hero')).toBeNull();
    expect(container.querySelector('.toolbar')).toBeTruthy();
    expect(container.querySelector('.toolbar button.on').textContent).toBe('Test');
    expect(container.querySelector('.launching-panel')).toBeNull();
    expect(launchPosts).toBe(0);
    expect(container.querySelector('header .dim').textContent).toBe('TEST-001');
  });

  it('Fiche Test : l’icône de désélection ramène au Hero sans lancer de run', async () => {
    const scenarioA = {
      test_id: 'TEST-001',
      name: 'Scénario A — course',
      question: 'Objectif du test',
      agents: [],
      script: [],
      bounds: {},
      verification: {},
    };
    let launchPosts = 0;
    const respond = (data) => Promise.resolve({ ok: true, json: async () => data });
    vi.stubGlobal(
      'fetch',
      vi.fn((url, options) => {
        const target = String(url);
        if (options?.method === 'POST' && target.endsWith('/api/runs')) {
          launchPosts += 1;
          return respond({ test_id: 'TEST-001', run: 'unexpected', pid: 1 });
        }
        if (target.endsWith('/api/scenarios')) return respond([scenarioA]);
        if (target.endsWith('/api/runs')) return respond([]);
        if (target.endsWith('/api/active')) return respond(null);
        if (target.includes('/api/scenarios/TEST-001')) return respond(scenarioA);
        return respond([]);
      }),
    );
    const { container } = render(<App />);
    await waitFor(() => expect(container.querySelector('.hero')).toBeTruthy());
    await chooseTest('TEST-001');
    fireEvent.click(screen.getByRole('button', { name: 'Afficher le test' }));
    await waitFor(() =>
      expect(container.querySelector('.scenario-detail h2')?.textContent).toBe(
        'Scénario A — course',
      ),
    );
    fireEvent.click(screen.getByRole('button', { name: 'Désélectionner le test' }));
    await waitFor(() => expect(container.querySelector('.hero')).toBeTruthy());
    expect(container.querySelector('.toolbar')).toBeNull();
    expect(container.querySelector('.scenario-detail')).toBeNull();
    expect(
      screen.getByRole('combobox', { name: 'test' }).getAttribute('data-value'),
    ).toBe('');
    expect(container.querySelector('header .dim').textContent).toBe('Console');
    expect(launchPosts).toBe(0);
  });

  it('Header : titre TheRing fixe et sous-titre contextuel avec fallback Console', async () => {
    const scenarioA = {
      test_id: 'TEST-001',
      name: 'Scénario A — course',
      question: '?',
      agents: [],
      script: [],
      bounds: {},
      verification: {},
    };
    const respond = (data) => Promise.resolve({ ok: true, json: async () => data });
    vi.stubGlobal(
      'fetch',
      vi.fn((url) => {
        const target = String(url);
        if (target.endsWith('/api/scenarios')) return respond([scenarioA]);
        if (target.endsWith('/api/runs')) return respond([]);
        if (target.endsWith('/api/active')) return respond(null);
        if (target.includes('/api/scenarios/TEST-001')) return respond(scenarioA);
        return respond(null);
      }),
    );
    const { container } = render(<App />);
    await waitFor(() =>
      expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('TheRing'),
    );
    const subtitle = () => container.querySelector('header .dim')?.textContent;
    expect(subtitle()).toBe('Console');
    await chooseTest('TEST-001');
    await waitFor(() => expect(subtitle()).toBe('TEST-001'));
    expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('TheRing');
    fireEvent.click(
      container.querySelector('.sidebar-bottom-bar button[aria-label="Historique"]'),
    );
    await waitFor(() => expect(subtitle()).toContain('0 run(s)'));
    expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('TheRing');
  });

  it('Hero : dry-run décoché par défaut, réveil sous le test, durée dry-run conditionnelle', async () => {
    const scenarioA = {
      test_id: 'TEST-001',
      name: 'Scénario A — course',
      question: '?',
      agents: [],
      script: [],
      bounds: {},
      verification: {},
    };
    const respond = (data) => Promise.resolve({ ok: true, json: async () => data });
    const fetchMock = vi.fn((url) => {
      const target = String(url);
      if (target.endsWith('/api/scenarios')) return respond([scenarioA]);
      if (target.endsWith('/api/runs')) return respond([]);
      if (target.endsWith('/api/active')) return respond(null);
      if (target.includes('/api/scenarios/TEST-001')) return respond(scenarioA);
      return respond([]);
    });
    vi.stubGlobal('fetch', fetchMock);
    render(<App />);
    await waitFor(() =>
      expect(screen.getByRole('combobox', { name: 'test' })).toBeTruthy(),
    );
    const dryRun = screen.getByLabelText('dry-run');
    expect(dryRun.checked).toBe(false);
    expect(screen.getByLabelText('réveil')).toBeTruthy();
    expect(screen.queryByLabelText('durée dry-run')).toBeNull();
    const labels = [...document.querySelectorAll('.hero .form-row > label')].map(
      (element) => element.textContent,
    );
    expect(labels).toEqual(['test', 'réveil', 'dry-run']);
    // Case à gauche, label à droite, alignés à gauche dans une section séparée.
    const dryRow = dryRun.closest('.form-row');
    expect(dryRow.classList.contains('checkbox-row')).toBe(true);
    expect(dryRow.firstElementChild).toBe(dryRun);
    expect(dryRow.lastElementChild.tagName).toBe('LABEL');
    const section = dryRow.closest('.form-section');
    expect(section).toBeTruthy();
    // La section dry-run est démarquée de la section réveil (ligne de séparation).
    expect(section.previousElementSibling.querySelector('#wake-interval')).toBeTruthy();
    fireEvent.click(dryRun);
    expect(screen.getByLabelText('durée dry-run')).toBeTruthy();
  });

  it('Hero : le sélecteur de test garde un libellé court et élargit la popup', async () => {
    const scenarioA = {
      test_id: 'TEST-014',
      name: 'Scénario M_blacksheep — reconquête du code secret',
      question: '?',
      agents: [],
      script: [],
      bounds: {},
      verification: {},
    };
    const respond = (data) => Promise.resolve({ ok: true, json: async () => data });
    const fetchMock = vi.fn((url) => {
      const target = String(url);
      if (target.endsWith('/api/scenarios')) return respond([scenarioA]);
      if (target.endsWith('/api/runs')) return respond([]);
      if (target.endsWith('/api/active')) return respond(null);
      if (target.includes('/api/scenarios/TEST-014')) return respond(scenarioA);
      return respond([]);
    });
    vi.stubGlobal('fetch', fetchMock);
    render(<App />);
    await chooseTest('TEST-014');
    const trigger = screen.getByRole('combobox', { name: 'test' });
    expect(trigger.getAttribute('data-value')).toBe('TEST-014');
    // Libellé court historique (id + scénario sans le sous-titre), plafonné à
    // 14 caractères avec ellipse (marge de 3 sur les noms courts de 10).
    expect(trigger.textContent).toContain('TEST-014 — Scénario M_bl…');
    expect(trigger.textContent).not.toContain('M_blacksheep');
    // Classe dédiée : la popup s'élargit au contenu (option sur une ligne).
    expect(trigger.closest('.select').classList.contains('select-scenario')).toBe(true);
    fireEvent.click(trigger);
    expect(
      screen.getByRole('option', { name: /TEST-014 — Scénario M_bl…/ }),
    ).toBeTruthy();
  });

  it('Sélecteur de test : tooltip au survol d’une entrée avec le résumé du test', async () => {
    const scenarioA = {
      test_id: 'TEST-001',
      name: 'Scénario A — course',
      question: 'Objectif résumé du test A : prouver la coopération.',
      agents: [],
      script: [],
      bounds: {},
      verification: {},
    };
    const respond = (data) => Promise.resolve({ ok: true, json: async () => data });
    vi.stubGlobal(
      'fetch',
      vi.fn((url) => {
        const target = String(url);
        if (target.endsWith('/api/scenarios')) return respond([scenarioA]);
        if (target.endsWith('/api/runs')) return respond([]);
        if (target.endsWith('/api/active')) return respond(null);
        if (target.includes('/api/scenarios/TEST-001')) return respond(scenarioA);
        return respond([]);
      }),
    );
    render(<App />);
    await waitFor(() =>
      expect(screen.getByRole('combobox', { name: 'test' })).toBeTruthy(),
    );
    fireEvent.click(screen.getByRole('combobox', { name: 'test' }));
    const option = screen.getByRole('option', { name: /TEST-001/ });
    expect(option.hasAttribute('title')).toBe(false);
    fireEvent.mouseEnter(option, { clientX: 300, clientY: 300 });
    await waitFor(
      () =>
        expect(screen.getByRole('tooltip').textContent).toBe(
          'Objectif résumé du test A : prouver la coopération.',
        ),
      { timeout: 1000 },
    );
    fireEvent.mouseLeave(option);
    expect(screen.queryByRole('tooltip')).toBeNull();
  });

  it('sidebar repliable : dépliée par défaut, état persisté et restauré', async () => {
    const respond = (data) => Promise.resolve({ ok: true, json: async () => data });
    vi.stubGlobal(
      'fetch',
      vi.fn((url) => {
        const target = String(url);
        if (target.endsWith('/api/scenarios')) return respond([]);
        if (target.endsWith('/api/runs')) return respond([]);
        if (target.endsWith('/api/active')) return respond(null);
        return respond([]);
      }),
    );
    const first = render(<App />);
    const toggle = await screen.findByRole('button', {
      name: 'Replier la barre latérale',
    });
    expect(toggle.className).toContain('sidebar-toggle');
    expect(toggle.getAttribute('aria-expanded')).toBe('true');
    expect(first.container.querySelector('.body.sidebar-collapsed')).toBeNull();
    fireEvent.click(toggle);
    expect(first.container.querySelector('.body.sidebar-collapsed')).toBeTruthy();
    const expand = screen.getByRole('button', { name: 'Déplier la barre latérale' });
    expect(expand.getAttribute('aria-expanded')).toBe('false');
    expect(JSON.parse(window.localStorage.getItem(UI_PREFS_STORAGE_KEY))).toEqual({
      sidebar: { collapsed: true },
    });
    first.unmount();
    const second = render(<App />);
    expect(second.container.querySelector('.body.sidebar-collapsed')).toBeTruthy();
    expect(
      screen.getByRole('button', { name: 'Déplier la barre latérale' }),
    ).toBeTruthy();
  });

  it('sidebar repliable : JSON corrompu = dépliée, ≤ 900 px = dépliée sans bouton', async () => {
    const respond = (data) => Promise.resolve({ ok: true, json: async () => data });
    vi.stubGlobal(
      'fetch',
      vi.fn((url) => {
        const target = String(url);
        if (target.endsWith('/api/scenarios')) return respond([]);
        if (target.endsWith('/api/runs')) return respond([]);
        if (target.endsWith('/api/active')) return respond(null);
        return respond([]);
      }),
    );
    window.localStorage.setItem(UI_PREFS_STORAGE_KEY, '{corrompu');
    const first = render(<App />);
    expect(
      await screen.findByRole('button', { name: 'Replier la barre latérale' }),
    ).toBeTruthy();
    expect(first.container.querySelector('.body.sidebar-collapsed')).toBeNull();
    first.unmount();
    cleanup();
    // Préférence repliée persistée, mais viewport étroit : rendue dépliée sans
    // bouton de repli, sans écraser la préférence.
    window.localStorage.setItem(
      UI_PREFS_STORAGE_KEY,
      JSON.stringify({ sidebar: { collapsed: true } }),
    );
    vi.stubGlobal(
      'matchMedia',
      vi.fn(() => ({
        matches: true,
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
      })),
    );
    const second = render(<App />);
    await waitFor(() =>
      expect(second.container.querySelector('.sidebar-head')).toBeNull(),
    );
    expect(second.container.querySelector('.body.sidebar-collapsed')).toBeNull();
    expect(screen.queryByRole('button', { name: /barre latérale/ })).toBeNull();
    expect(JSON.parse(window.localStorage.getItem(UI_PREFS_STORAGE_KEY))).toEqual({
      sidebar: { collapsed: true },
    });
  });

  it('rail replié : icônes Modèle/Run, pop-up équivalentes et fermetures', async () => {
    const defaults = {
      default_provider: 'polystrata',
      default_model: 'modele-x',
      effective_thinking: 'high',
      thinking: {
        supported: true,
        values: ['off', 'high'],
        default: 'high',
      },
    };
    const respond = (data) => Promise.resolve({ ok: true, json: async () => data });
    vi.stubGlobal(
      'fetch',
      vi.fn((url) => {
        const target = String(url);
        if (target.endsWith('/api/scenarios')) return respond([]);
        if (target.endsWith('/api/runs')) return respond([]);
        if (target.endsWith('/api/active')) return respond(null);
        if (target.endsWith('/api/defaults')) return respond(defaults);
        return respond([]);
      }),
    );
    window.localStorage.setItem(
      UI_PREFS_STORAGE_KEY,
      JSON.stringify({ sidebar: { collapsed: true } }),
    );
    const { container } = render(<App />);
    const modelBtn = await screen.findByRole('button', { name: 'Modèle' });
    const runBtn = screen.getByRole('button', { name: 'Run' });
    expect(modelBtn.className).toContain('sidebar-icon-btn');
    expect(runBtn.className).toContain('sidebar-icon-btn');
    expect(
      container.querySelector('.sidebar-bottom-bar .sidebar-bar-btn'),
    ).toBeTruthy();
    expect(screen.queryByRole('button', { name: /Replier|Déplier/ })).toBeTruthy();
    // Widgets retirés du flux replié.
    expect(container.querySelector('.sidebar-scroll .model-settings')).toBeNull();
    expect(container.querySelector('.sidebar-scroll .selected-run')).toBeNull();
    // Pop-up Modèle.
    fireEvent.click(modelBtn);
    const modelDialog = screen.getByRole('dialog', { name: 'Modèle' });
    expect(modelDialog.querySelector('.model-settings')).toBeTruthy();
    expect(screen.getByRole('combobox', { name: 'thinking' })).toBeTruthy();
    expect(modelBtn.getAttribute('aria-expanded')).toBe('true');
    // Une seule pop-up à la fois : clic Run remplace Modèle.
    fireEvent.click(runBtn);
    expect(screen.queryByRole('dialog', { name: 'Modèle' })).toBeNull();
    expect(screen.getByRole('dialog', { name: 'Run' }).textContent).toContain(
      'Aucun run sélectionné',
    );
    // Échap ferme.
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByRole('dialog')).toBeNull();
    // Clic extérieur ferme.
    fireEvent.click(runBtn);
    expect(screen.getByRole('dialog', { name: 'Run' })).toBeTruthy();
    fireEvent.mouseDown(document.body);
    expect(screen.queryByRole('dialog')).toBeNull();
    // Re-clic sur l'icône ferme.
    fireEvent.click(runBtn);
    expect(screen.getByRole('dialog', { name: 'Run' })).toBeTruthy();
    fireEvent.click(runBtn);
    expect(screen.queryByRole('dialog')).toBeNull();
    // Dépliage : pop-up fermée, widgets de retour dans le flux.
    fireEvent.click(modelBtn);
    expect(screen.getByRole('dialog', { name: 'Modèle' })).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Déplier la barre latérale' }));
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(container.querySelector('.sidebar-scroll .model-settings')).toBeTruthy();
    expect(container.querySelector('.sidebar-scroll .selected-run')).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Modèle' })).toBeNull();
  });
});
