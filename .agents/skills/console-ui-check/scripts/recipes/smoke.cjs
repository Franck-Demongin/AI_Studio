/**
 * Recette `smoke` — chargement de la Console, absence de débordement horizontal
 * global (le probe ajoute le check « zéro erreur console »).
 *
 * Contrat de recette : fonction async ({ page, width, height }) =>
 *   { measures, checks: [{ name, ok, detail }] }.
 */

'use strict';

module.exports = async ({ page }) => {
  await page.waitForSelector('.app', { timeout: 10000 });
  const info = await page.evaluate(() => ({
    innerWidth: window.innerWidth,
    innerHeight: window.innerHeight,
    docScrollWidth: document.documentElement.scrollWidth,
    bodyScrollWidth: document.body.scrollWidth,
    app: Boolean(document.querySelector('.app')),
    sidebar: Boolean(document.querySelector('.body > aside')),
    bottomBar: Boolean(document.querySelector('.sidebar-bottom-bar')),
    title: document.title,
  }));
  const noOverflow = info.docScrollWidth <= info.innerWidth;
  const checks = [
    {
      name: 'console_loaded',
      ok: info.app && info.sidebar,
      detail: `app=${info.app} sidebar=${info.sidebar} bottomBar=${info.bottomBar} title="${info.title}"`,
    },
    {
      name: 'no_horizontal_overflow',
      ok: noOverflow,
      detail: `scrollWidth=${info.docScrollWidth} innerWidth=${info.innerWidth}`,
    },
  ];
  return {
    measures: {
      viewport: `${info.innerWidth}x${info.innerHeight}`,
      docScrollWidth: info.docScrollWidth,
      bodyScrollWidth: info.bodyScrollWidth,
    },
    checks,
  };
};
