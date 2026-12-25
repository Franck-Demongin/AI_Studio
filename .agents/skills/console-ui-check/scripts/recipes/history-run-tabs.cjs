/**
 * Recette `history-run-tabs` — ouvre dans l'Historique le premier run du test
 * ciblé puis capture les onglets Console et Scène.
 *
 * Test ciblé : variable d'environnement `UI_CHECK_TEST_ID` (défaut `TEST-015`).
 * Le run ouvert est le premier de la liste (ordre de l'Historique) dont la
 * cellule test correspond exactement à cet identifiant.
 *
 * Contrat de recette : fonction async ({ page, width, height }) =>
 *   { measures, checks: [{ name, ok, detail }], captures }.
 * Chaque capture porte un `prepare` exécuté juste avant la prise de vue
 * (sélection de l'onglet + attente du contenu).
 */

'use strict';

const TARGET_TABS = [
  { key: 'console', label: 'Console', ready: '.console-recap' },
  { key: 'scene', label: 'Scène', ready: '.scene-body' },
];

module.exports = async ({ page }) => {
  const targetTestId = process.env.UI_CHECK_TEST_ID || 'TEST-015';

  await page.waitForSelector('.sidebar-bottom-bar button[aria-label="Historique"]', {
    timeout: 10000,
  });
  await page
    .locator('.sidebar-bottom-bar button[aria-label="Historique"]')
    .click();
  await page.waitForSelector('.history', { timeout: 10000 });
  try {
    await page.waitForSelector('.history-table tbody tr', { timeout: 10000 });
  } catch (err) {
    throw new Error(
      "aucun run affiché dans l'Historique (vérifier AI_STUDIO_RUNS_DIR / --real-config)",
    );
  }

  const rows = page.locator('.history-table tbody tr');
  const rowCount = await rows.count();
  let targetIndex = -1;
  let targetRun = '';
  let targetDate = '';
  for (let index = 0; index < rowCount; index += 1) {
    const row = rows.nth(index);
    const testId = (
      (await row.locator('.history-test strong').first().textContent()) || ''
    ).trim();
    if (testId !== targetTestId) continue;
    targetIndex = index;
    targetRun = (
      (await row.locator('.history-run-id').first().textContent()) || ''
    ).trim();
    targetDate = (
      (await row.locator('.history-date').first().textContent()) || ''
    ).trim();
    break;
  }
  if (targetIndex < 0) {
    throw new Error(
      `aucun run ${targetTestId} dans l'Historique (${rowCount} ligne(s) affichée(s))`,
    );
  }

  const targetRow = rows.nth(targetIndex);
  const openButton = targetRow.locator('.history-actions button').first();
  const openLabel = ((await openButton.textContent()) || '').trim();
  if (!/ouvrir/i.test(openLabel)) {
    throw new Error(
      `le premier run ${targetTestId} n'est pas ouvrable (action proposée : « ${openLabel || 'aucune'} »)`,
    );
  }
  await openButton.click();
  await page.waitForSelector('.console-recap', { timeout: 15000 });

  const checks = [
    {
      name: 'run_opened',
      ok: true,
      detail: `${targetTestId}/${targetRun} ouvert depuis la ligne ${targetIndex + 1} (${targetDate})`,
    },
  ];

  const captures = TARGET_TABS.map((tab) => ({
    name: tab.key,
    prepare: async (activePage) => {
      const label = new RegExp(`^\\s*${tab.label}\\s*$`);
      const button = activePage
        .locator('.toolbar button')
        .filter({ hasText: label })
        .first();
      await button.waitFor({ state: 'visible', timeout: 10000 });
      await button.click();
      await activePage.waitForSelector(tab.ready, { timeout: 15000 });
      await activePage
        .locator('.toolbar button.on')
        .filter({ hasText: label })
        .first()
        .waitFor({ state: 'visible', timeout: 10000 });
      // Laisse la transition CSS de l'onglet actif se terminer avant la capture.
      await activePage.waitForTimeout(300);
    },
  }));

  return {
    measures: {
      targetTestId,
      historyRows: rowCount,
      targetRowIndex: targetIndex + 1,
      selectedRun: targetRun,
      selectedDate: targetDate,
      tabs: TARGET_TABS.map((tab) => tab.label),
    },
    checks,
    captures,
  };
};
