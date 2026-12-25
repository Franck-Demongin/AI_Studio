/**
 * Recette `provider-menu` — pop-up de sélection providers/modèles (ProviderMenu).
 *
 * Ouvre le pop-up, vérifie les deux colonnes, les providers/modèles et les
 * capacités, puis sélectionne un autre provider pour vérifier le rechargement
 * des modèles. Les appels `/api/providers` et `/api/providers/<id>/models` sont
 * mockés localement par `page.route` (déterministe, hors ligne, aucun POST ni
 * mutation de configuration). Captures : viewport + pop-up ciblé.
 *
 * Contrat de recette : fonction async ({ page, width, height }) =>
 *   { measures, checks, captures }.
 */

'use strict';

const PROVIDERS = {
  providers: [
    {
      id: 'fixture',
      is_default: true,
      lifecycle: 'remote',
      local: false,
      key_present: false,
      requires_key: true,
      default_model: 'fixture-model',
    },
    {
      id: 'remote-alt',
      is_default: false,
      lifecycle: 'remote',
      local: false,
      key_present: true,
      requires_key: true,
      default_model: 'fixture-alt',
    },
  ],
  default_provider: 'fixture',
  error: null,
};

const CAPS = (overrides = {}) => ({
  streaming: true,
  tools: true,
  usage: true,
  seed: false,
  temperature: false,
  reasoning_effort: false,
  reasoning: false,
  ...overrides,
});

const THINKING = {
  supported: false,
  values: [],
  default: null,
  request_param: null,
  response_field: null,
  source: 'default',
};

const MODELS = {
  fixture: {
    provider: 'fixture',
    models: [
      {
        id: 'fixture-model',
        name: 'fixture-model',
        local: false,
        capabilities: CAPS({ reasoning: true, reasoning_effort: true }),
        thinking: THINKING,
      },
      {
        id: 'fixture-model-mini',
        name: 'fixture-model-mini',
        local: true,
        capabilities: CAPS({ seed: true, temperature: true }),
        thinking: THINKING,
      },
    ],
    error: null,
  },
  'remote-alt': {
    provider: 'remote-alt',
    models: [
      {
        id: 'fixture-alt',
        name: 'fixture-alt',
        local: false,
        capabilities: CAPS({ reasoning: true, reasoning_effort: true }),
        thinking: THINKING,
      },
      {
        id: 'fixture-alt-2',
        name: 'fixture-alt-2',
        local: false,
        capabilities: CAPS({ temperature: true }),
        thinking: THINKING,
      },
    ],
    error: null,
  },
};

async function readState(page) {
  return page.evaluate(() => {
    const popup = document.querySelector('.provider-popup');
    const rect = popup ? popup.getBoundingClientRect() : null;
    const providers = [
      ...document.querySelectorAll(
        '.provider-list[aria-label="Providers"] .provider-option',
      ),
    ].map((button) => ({
      text: button.textContent.trim(),
      pressed: button.getAttribute('aria-pressed') === 'true',
      selected: button.classList.contains('on'),
      isDefault: Boolean(
        [...button.querySelectorAll('.chip')].find(
          (chip) => chip.textContent.trim() === 'défaut',
        ),
      ),
    }));
    const models = [
      ...document.querySelectorAll(
        '.provider-list[aria-label="Modèles"] .provider-model-option',
      ),
    ].map((button) => ({
      text:
        button.querySelector('.provider-model-name')?.textContent.trim() || '',
      caps: [...button.querySelectorAll('.cap-icon')].map((icon) =>
        icon.getAttribute('aria-label'),
      ),
    }));
    return {
      popup: rect
        ? {
            x: Math.round(rect.x),
            y: Math.round(rect.y),
            width: Math.round(rect.width),
            height: Math.round(rect.height),
          }
        : null,
      columns: document.querySelectorAll('.provider-column').length,
      triggerExpanded:
        document
          .querySelector('.provider-menu-toggle')
          ?.getAttribute('aria-expanded') || null,
      providers,
      models,
      errors: [...document.querySelectorAll('.provider-error')].map((el) =>
        el.textContent.trim(),
      ),
    };
  });
}

module.exports = async ({ page }) => {
  let mockedProviderCalls = 0;
  const mutations = [];
  page.on('request', (request) => {
    if (
      request.method() !== 'GET' &&
      new URL(request.url()).pathname.startsWith('/api/')
    ) {
      mutations.push(`${request.method()} ${new URL(request.url()).pathname}`);
    }
  });
  await page.route('**/api/providers**', async (route) => {
    const url = new URL(route.request().url());
    if (url.pathname === '/api/providers') {
      mockedProviderCalls += 1;
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify(PROVIDERS),
      });
    }
    const match = url.pathname.match(/^\/api\/providers\/([^/]+)\/models$/);
    if (match) {
      const providerId = decodeURIComponent(match[1]);
      const payload = MODELS[providerId];
      if (payload) {
        mockedProviderCalls += 1;
        return route.fulfill({
          status: 200,
          contentType: 'application/json',
          body: JSON.stringify(payload),
        });
      }
    }
    return route.continue();
  });

  await page.waitForSelector('.provider-menu-toggle', { timeout: 10000 });
  await page.locator('.provider-menu-toggle').click();
  await page.waitForSelector('.provider-popup', { timeout: 5000 });
  await page.waitForSelector(
    '.provider-list[aria-label="Providers"] .provider-option',
    { timeout: 5000 },
  );
  await page.waitForSelector(
    '.provider-list[aria-label="Modèles"] .provider-model-option',
    { timeout: 5000 },
  );
  const initial = await readState(page);

  await page
    .locator('.provider-list[aria-label="Providers"] .provider-option', {
      hasText: 'remote-alt',
    })
    .click();
  await page.waitForFunction(
    () =>
      [
        ...document.querySelectorAll(
          '.provider-list[aria-label="Modèles"] .provider-model-name',
        ),
      ].some((el) => el.textContent.trim() === 'fixture-alt'),
    null,
    { timeout: 5000 },
  );
  const afterSwitch = await readState(page);

  const checks = [
    {
      name: 'popup_open_two_columns',
      ok: Boolean(
        initial.popup &&
          initial.popup.width > 0 &&
          initial.popup.height > 0 &&
          initial.columns === 2 &&
          initial.triggerExpanded === 'true',
      ),
      detail: `popup=${JSON.stringify(initial.popup)} colonnes=${initial.columns} expanded=${initial.triggerExpanded}`,
    },
    {
      name: 'providers_listed',
      ok:
        initial.providers.length === 2 &&
        initial.providers.some((p) => p.text.includes('fixture') && p.isDefault) &&
        initial.providers.some((p) => p.text.includes('remote-alt')),
      detail: `providers=${initial.providers.map((p) => p.text).join(', ')}`,
    },
    {
      name: 'models_initial_loaded',
      ok:
        initial.models.length === 2 &&
        initial.models.some((m) => m.text === 'fixture-model') &&
        initial.errors.length === 0,
      detail: `modèles=${initial.models.map((m) => m.text).join(', ')} erreurs=${initial.errors.length}`,
    },
    {
      name: 'capabilities_visible',
      ok: initial.models.some((m) => m.caps.includes('tools')),
      detail: `caps=${initial.models.map((m) => `${m.text}[${m.caps.join(',')}]`).join(' ; ')}`,
    },
    {
      name: 'provider_switch_updates_models',
      ok:
        afterSwitch.models.length === 2 &&
        afterSwitch.models.some((m) => m.text === 'fixture-alt') &&
        afterSwitch.models.some((m) => m.text === 'fixture-alt-2') &&
        afterSwitch.providers.some(
          (p) => p.text.includes('remote-alt') && p.pressed && p.selected,
        ) &&
        afterSwitch.errors.length === 0,
      detail: `modèles=${afterSwitch.models.map((m) => m.text).join(', ')} providers=${afterSwitch.providers.map((p) => `${p.text}:${p.pressed ? 'on' : 'off'}`).join(' ')}`,
    },
    {
      name: 'no_api_mutation',
      ok: mutations.length === 0,
      detail: mutations.length === 0 ? 'aucune requête non-GET' : mutations.join(', '),
    },
  ];

  return {
    measures: {
      popup: initial.popup,
      providers: initial.providers.map((p) => p.text),
      initialModels: initial.models.map((m) => m.text),
      switchedModels: afterSwitch.models.map((m) => m.text),
      mockedProviderCalls,
    },
    checks,
    captures: [
      { name: 'viewport' },
      { name: 'popup', selector: '.provider-popup', padding: 8 },
    ],
  };
};
