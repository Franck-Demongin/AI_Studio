/**
 * Recette `provider-menu-live` — pop-up providers/modèles sur DONNÉES RÉELLES.
 *
 * Variante live de `provider-menu` : aucun mock de route, aucun fixture de
 * provider. À lancer avec `--real-config` (l'orchestrateur copie en lecture
 * seule le `settings.toml` utilisateur dans un `XDG_CONFIG_HOME` temporaire) ;
 * les appels `/api/providers` et `/api/providers/<id>/models` sont les vrais
 * endpoints de la Console (lecture seule, GET uniquement, aucun POST).
 *
 * Les checks sont dynamiques : ils comparent l'UI au catalogue réel exposé par
 * `/api/providers`, choisissent un provider de bascule qui possède des modèles
 * et vérifient le rechargement. Captures : viewport + pop-up ciblé.
 *
 * Contrat de recette : fonction async ({ page, width, height }) =>
 *   { measures, checks, captures }.
 */

'use strict';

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

module.exports = async ({ page, baseUrl }) => {
  const mutations = [];
  page.on('request', (request) => {
    if (
      request.method() !== 'GET' &&
      new URL(request.url()).pathname.startsWith('/api/')
    ) {
      mutations.push(`${request.method()} ${new URL(request.url()).pathname}`);
    }
  });

  const catalogResponse = await page.request.get(`${baseUrl}/api/providers`);
  const catalog = await catalogResponse.json();
  const apiProviders = Array.isArray(catalog.providers)
    ? catalog.providers
    : [];
  const defaultProviderId =
    catalog.default_provider || apiProviders.find((p) => p.is_default)?.id;

  const apiModelsByProvider = {};
  for (const provider of apiProviders) {
    const response = await page.request.get(
      `${baseUrl}/api/providers/${encodeURIComponent(provider.id)}/models`,
    );
    if (response.ok()) {
      apiModelsByProvider[provider.id] = await response.json();
    }
  }
  const modelsOf = (providerId) =>
    (apiModelsByProvider[providerId]?.models || []).map(
      (model) => model.name || model.id,
    );

  const initialApiModels = modelsOf(defaultProviderId);
  const switchProvider =
    apiProviders.find(
      (p) => p.id !== defaultProviderId && modelsOf(p.id).length > 0,
    ) || apiProviders.find((p) => p.id !== defaultProviderId);
  const targetModels = switchProvider ? modelsOf(switchProvider.id) : [];

  await page.waitForSelector('.provider-menu-toggle', { timeout: 10000 });
  await page.locator('.provider-menu-toggle').click();
  await page.waitForSelector('.provider-popup', { timeout: 5000 });
  await page.waitForSelector(
    '.provider-list[aria-label="Providers"] .provider-option',
    { timeout: 5000 },
  );
  await page.waitForFunction(
    () => !document.querySelector('.provider-columns .dim'),
    null,
    { timeout: 15000 },
  );
  const initial = await readState(page);

  let afterSwitch = initial;
  if (switchProvider) {
    await page
      .locator('.provider-list[aria-label="Providers"] .provider-option', {
        hasText: switchProvider.id,
      })
      .first()
      .click();
    await page.waitForFunction(
      (expectedCount) =>
        document.querySelectorAll(
          '.provider-list[aria-label="Modèles"] .provider-model-option',
        ).length === expectedCount,
      targetModels.length,
      { timeout: 15000 },
    );
    afterSwitch = await readState(page);
  }

  const uiProviderIds = initial.providers.map((p) => p.text);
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
        apiProviders.length > 0 &&
        apiProviders.every((p) =>
          initial.providers.some((ui) => ui.text.includes(p.id)),
        ) &&
        initial.providers.some(
          (p) => p.text.includes(defaultProviderId) && p.isDefault,
        ),
      detail: `api=${apiProviders.map((p) => p.id).join(', ')} ui=${uiProviderIds.join(', ')} défaut=${defaultProviderId}`,
    },
    {
      name: 'models_initial_loaded',
      ok:
        initialApiModels.length > 0 &&
        initial.models.length === initialApiModels.length &&
        initial.models.every((m) => initialApiModels.includes(m.text)) &&
        initial.errors.length === 0,
      detail: `provider=${defaultProviderId} api=${initialApiModels.join(', ')} ui=${initial.models.map((m) => m.text).join(', ')} erreurs=${initial.errors.length}`,
    },
    {
      name: 'capabilities_visible',
      ok:
        initial.models.length > 0 &&
        initial.models.some((m) => m.caps.length > 0),
      detail: `caps=${initial.models.map((m) => `${m.text}[${m.caps.join(',')}]`).join(' ; ')}`,
    },
    {
      name: 'provider_switch_updates_models',
      ok: Boolean(switchProvider) &&
        afterSwitch.models.length === targetModels.length &&
        afterSwitch.models.every((m) => targetModels.includes(m.text)) &&
        afterSwitch.providers.some(
          (p) => p.text.includes(switchProvider.id) && p.pressed && p.selected,
        ) &&
        afterSwitch.errors.length === 0,
      detail: `cible=${switchProvider?.id ?? 'aucune'} api=${targetModels.join(', ')} ui=${afterSwitch.models.map((m) => m.text).join(', ')} providers=${afterSwitch.providers.map((p) => `${p.text}:${p.pressed ? 'on' : 'off'}`).join(' ')}`,
    },
    {
      name: 'no_api_mutation',
      ok: mutations.length === 0,
      detail:
        mutations.length === 0 ? 'aucune requête non-GET' : mutations.join(', '),
    },
  ];

  return {
    measures: {
      dataSource: 'settings.toml réel (copié en bac à sable)',
      popup: initial.popup,
      providers: uiProviderIds,
      defaultProvider: defaultProviderId,
      initialModels: initial.models.map((m) => m.text),
      switchedProvider: switchProvider?.id ?? null,
      switchedModels: afterSwitch.models.map((m) => m.text),
    },
    checks,
    captures: [
      { name: 'viewport' },
      { name: 'popup', selector: '.provider-popup', padding: 8 },
    ],
  };
};
