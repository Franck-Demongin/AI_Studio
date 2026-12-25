/**
 * Recette `history` — invariants de l'Historique Console (PRD-002) :
 * - bandeau de filtres sur une ligne à width >= 1024, wrap (> 1 ligne) à width <= 900 ;
 * - bottom bar sticky ancrée au bas du viewport ;
 * - scroll vertical limité au tableau (.history-table-wrap), en-tête sticky visible ;
 * Le probe ajoute le check « zéro erreur console ».
 *
 * Contrat de recette : fonction async ({ page, width, height }) =>
 *   { measures, checks: [{ name, ok, detail }] }.
 */

'use strict';

function countLines(items) {
  const centers = items.map((item) => item.top + item.height / 2).sort((a, b) => a - b);
  if (centers.length === 0) return 0;
  let lines = 1;
  let previous = centers[0];
  for (const center of centers.slice(1)) {
    if (center - previous > 12) lines += 1;
    previous = center;
  }
  return lines;
}

module.exports = async ({ page, width, height }) => {
  await page.waitForSelector('.sidebar-bottom-bar button[aria-label="Historique"]', {
    timeout: 10000,
  });
  await page.locator('.sidebar-bottom-bar button[aria-label="Historique"]').click();
  await page.waitForSelector('.history', { timeout: 10000 });
  try {
    await page.waitForSelector('.history-table tbody tr', { timeout: 10000 });
  } catch {
    throw new Error(
      "aucun run affiché dans l'Historique (vérifier AI_STUDIO_RUNS_DIR / --real-config)",
    );
  }

  const info = await page.evaluate(() => {
    const round = (value) => Math.round(value);
    const rectOf = (el) => {
      if (!el) return null;
      const rect = el.getBoundingClientRect();
      return {
        x: round(rect.x),
        y: round(rect.y),
        top: round(rect.top),
        bottom: round(rect.bottom),
        width: round(rect.width),
        height: round(rect.height),
      };
    };
    const toolbar = document.querySelector('.history-toolbar');
    const itemEls = [
      ...document.querySelectorAll(
        '.history-toolbar [role="combobox"], .history-toolbar > button, .history-filters > span',
      ),
    ];
    const items = itemEls.map((el) => {
      const rect = el.getBoundingClientRect();
      return {
        label: (
          el.getAttribute('aria-label') ||
          el.getAttribute('title') ||
          el.textContent ||
          ''
        )
          .trim()
          .slice(0, 40),
        top: rect.top,
        height: rect.height,
      };
    });
    const bottomBar = document.querySelector('.sidebar-bottom-bar');
    const wrap = document.querySelector('.history-table-wrap');
    const th = document.querySelector('.history-table th');
    const tabContent = document.querySelector('.tab-content');
    const rows = document.querySelectorAll('.history-table tbody tr').length;
    const wrapRectBefore = wrap ? wrap.getBoundingClientRect() : null;
    const thRectBefore = th ? th.getBoundingClientRect() : null;
    const wrapStyle = wrap ? getComputedStyle(wrap) : null;
    const thStyle = th ? getComputedStyle(th) : null;
    let tableScroll = {
      overflowAuto: Boolean(wrapStyle && /(auto|scroll)/.test(wrapStyle.overflowY)),
      thPositionSticky: Boolean(thStyle && thStyle.position === 'sticky'),
      scrollHeight: wrap ? wrap.scrollHeight : 0,
      clientHeight: wrap ? wrap.clientHeight : 0,
      scrolled: false,
      scrollTopAfter: 0,
      thStickyVisible: false,
      outerScrollTop: tabContent ? tabContent.scrollTop : 0,
    };
    if (wrap && wrap.scrollHeight > wrap.clientHeight + 1) {
      const wrapTopBefore = wrapRectBefore.top;
      wrap.scrollTop = wrap.scrollHeight;
      const wrapRectAfter = wrap.getBoundingClientRect();
      const thRectAfter = thRectBefore ? th.getBoundingClientRect() : null;
      tableScroll = {
        ...tableScroll,
        scrolled: true,
        scrollTopAfter: wrap.scrollTop,
        thStickyVisible: Boolean(
          thRectAfter &&
            thRectAfter.top >= wrapRectAfter.top - 1 &&
            thRectAfter.top <= wrapTopBefore + 4,
        ),
        outerScrollTop: tabContent ? tabContent.scrollTop : 0,
      };
      wrap.scrollTop = 0;
    }
    return {
      viewport: { width: window.innerWidth, height: window.innerHeight },
      toolbar: {
        height: toolbar ? round(toolbar.getBoundingClientRect().height) : 0,
        items,
        lines: Math.max(1, items.length === 0 ? 0 : 1),
      },
      bottomBar: rectOf(bottomBar),
      table: { rows, ...tableScroll },
    };
  });

  const lines = countLines(info.toolbar.items);
  info.toolbar.lines = lines;

  const checks = [];
  if (width >= 1024) {
    checks.push({
      name: 'toolbar_single_line',
      ok: lines === 1,
      detail: `width=${width} lignes=${lines} (attendu 1)`,
    });
  } else if (width <= 900) {
    checks.push({
      name: 'toolbar_wraps',
      ok: lines > 1,
      detail: `width=${width} lignes=${lines} (attendu > 1)`,
    });
  }

  const bar = info.bottomBar;
  const stickyOk = Boolean(
    bar &&
      Math.abs(bar.bottom - info.viewport.height) <= 1 &&
      bar.top < info.viewport.height,
  );
  checks.push({
    name: 'bottom_bar_sticky',
    ok: stickyOk,
    detail: bar
      ? `bottom=${bar.bottom} viewportHeight=${info.viewport.height} height=${bar.height}`
      : 'bottom bar absente',
  });

  const table = info.table;
  const overflow = table.scrollHeight > table.clientHeight + 1;
  const scrollOk = overflow
    ? table.scrolled &&
      table.scrollTopAfter > 0 &&
      table.thStickyVisible &&
      table.outerScrollTop === 0
    : table.overflowAuto && table.thPositionSticky;
  checks.push({
    name: 'table_internal_scroll',
    ok: scrollOk,
    detail: overflow
      ? `rows=${table.rows} scroll=${table.scrollTopAfter}/${table.scrollHeight - table.clientHeight} thSticky=${table.thStickyVisible} outerScroll=${table.outerScrollTop}`
      : `pas de débordement (h=${height}, rows=${table.rows}) cssScroll=${table.overflowAuto} thSticky=${table.thPositionSticky}`,
  });

  return {
    measures: {
      viewport: `${info.viewport.width}x${info.viewport.height}`,
      toolbarLines: lines,
      toolbarHeight: info.toolbar.height,
      bottomBarBottom: bar ? bar.bottom : null,
      tableRows: table.rows,
      tableScrollable: overflow,
      tableScrollHeight: table.scrollHeight,
      tableClientHeight: table.clientHeight,
    },
    checks,
  };
};
