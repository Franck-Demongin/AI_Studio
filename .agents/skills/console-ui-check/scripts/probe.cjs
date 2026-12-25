#!/usr/bin/env node
/**
 * Probe Playwright/Firefox du skill console-ui-check.
 *
 * Usage :
 *   node probe.cjs --base-url http://127.0.0.1:PORT --recipe smoke \
 *     [--widths 1600,1440,...] [--height 900] [--out DIR] \
 *     [--device-scale-factor 1] [--json]
 *
 * Répond directement sur stdout : mesures, checks PASS/FAIL, chemins des
 * captures, erreurs console ; code de sortie 0 si tout passe, 1 sinon.
 * Playwright est résolu depuis l'installation npm GLOBALE (`npm root -g`),
 * surchargeable par PLAYWRIGHT_GLOBAL_ROOT ou PLAYWRIGHT_MODULE. Aucun
 * executablePath codé en dur : Firefox est celui du paquet Playwright global.
 *
 * Captures : sans `captures` dans le résultat de recette, une capture viewport
 * unique `<recipe>-<width>.png` (compatibilité). Avec `captures`, chaque entrée
 * `{ name?, selector? | clip?, padding? }` produit `<recipe>-<width>-<name>.png`
 * (élément ciblé, zone clippée ou viewport).
 */

'use strict';

const fs = require('node:fs');
const path = require('node:path');
const { execFileSync } = require('node:child_process');

const DEFAULT_WIDTHS = '1600,1440,1280,1024,900,800,700';
const DEFAULT_HEIGHT = 900;
const DEFAULT_RECIPE = 'history';

function fail(message) {
  console.error(`ERREUR: ${message}`);
  process.exit(1);
}

function parseArgs(argv) {
  const args = {
    baseUrl: null,
    recipe: DEFAULT_RECIPE,
    widths: DEFAULT_WIDTHS,
    height: DEFAULT_HEIGHT,
    out: null,
    deviceScaleFactor: '1',
    json: false,
  };
  for (let i = 0; i < argv.length; i += 1) {
    const token = argv[i];
    if (token === '--json') {
      args.json = true;
      continue;
    }
    if (!token.startsWith('--')) {
      throw new Error(`argument inattendu : ${token}`);
    }
    const key = token.slice(2);
    const value = argv[i + 1];
    if (value === undefined || value.startsWith('--')) {
      throw new Error(`valeur manquante pour ${token}`);
    }
    i += 1;
    if (key === 'base-url') args.baseUrl = value;
    else if (key === 'recipe') args.recipe = value;
    else if (key === 'widths') args.widths = value;
    else if (key === 'height') args.height = value;
    else if (key === 'out') args.out = value;
    else if (key === 'device-scale-factor') args.deviceScaleFactor = value;
    else throw new Error(`option inconnue : ${token}`);
  }
  if (!args.baseUrl) throw new Error('--base-url requis');
  return args;
}

function parseWidths(raw) {
  const widths = raw
    .split(',')
    .map((part) => Number.parseInt(part.trim(), 10))
    .filter((value) => Number.isInteger(value) && value > 0);
  if (widths.length === 0) throw new Error(`largeurs invalides : ${raw}`);
  return widths;
}

function loadPlaywright() {
  const candidates = [];
  if (process.env.PLAYWRIGHT_MODULE) {
    candidates.push(process.env.PLAYWRIGHT_MODULE);
  }
  let globalRoot = process.env.PLAYWRIGHT_GLOBAL_ROOT || '';
  if (!globalRoot) {
    try {
      globalRoot = execFileSync('npm', ['root', '-g'], {
        encoding: 'utf8',
        stdio: ['ignore', 'pipe', 'ignore'],
      }).trim();
    } catch (err) {
      throw new Error(
        `impossible de localiser npm root -g (${err.message}) — installer ` +
          'Playwright globalement : npm install -g playwright@1.64.0',
      );
    }
  }
  if (globalRoot) candidates.push(path.join(globalRoot, 'playwright'));
  const details = [];
  for (const candidate of candidates) {
    try {
      return require(candidate);
    } catch (err) {
      details.push(`${candidate}: ${err.message.split('\n')[0]}`);
    }
  }
  throw new Error(
    'Playwright introuvable (installation globale npm attendue). ' +
      'Installer : npm install -g playwright@1.64.0 ; vérifier ensuite le ' +
      'navigateur : playwright install firefox (surcharges possibles : ' +
      'PLAYWRIGHT_GLOBAL_ROOT, PLAYWRIGHT_MODULE). ' +
      `Détail : ${details.join(' | ')}`,
  );
}

function loadRecipe(name) {
  const recipePath = path.join(__dirname, 'recipes', `${name}.cjs`);
  if (!fs.existsSync(recipePath)) {
    let available = [];
    try {
      available = fs
        .readdirSync(path.join(__dirname, 'recipes'))
        .filter((file) => file.endsWith('.cjs'))
        .map((file) => file.slice(0, -4))
        .sort();
    } catch (_err) {
      available = [];
    }
    throw new Error(
      `recette inconnue : « ${name} » (disponibles : ${available.join(', ') || 'aucune'})`,
    );
  }
  const recipe = require(recipePath);
  if (typeof recipe !== 'function') {
    throw new Error(`la recette « ${name} » doit exporter une fonction async`);
  }
  return recipe;
}

function normalizeRecipeResult(raw) {
  if (!raw || typeof raw !== 'object') {
    return {
      measures: {},
      checks: [{ name: 'recipe_result', ok: false, detail: 'résultat vide' }],
      captures: null,
    };
  }
  const measures = raw.measures && typeof raw.measures === 'object' ? raw.measures : {};
  const checks = [];
  if (Array.isArray(raw.checks)) {
    for (const item of raw.checks) {
      if (!item || typeof item !== 'object' || typeof item.name !== 'string') continue;
      checks.push({
        name: item.name,
        ok: Boolean(item.ok),
        detail:
          item.detail === undefined || item.detail === null ? '' : String(item.detail),
      });
    }
  }
  let captures = null;
  if (Array.isArray(raw.captures)) captures = raw.captures;
  else if (raw.capture && typeof raw.capture === 'object') captures = [raw.capture];
  return { measures, checks, captures };
}

function sanitizeCaptureName(raw, fallback) {
  const value = String(raw || fallback || 'capture')
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9._-]+/g, '-')
    .replace(/^-+|-+$/g, '');
  return value || fallback || 'capture';
}

async function captureScreenshots(page, recipeName, width, outputDir, rawCaptures) {
  const explicit = Array.isArray(rawCaptures) && rawCaptures.length > 0;
  const specs = explicit ? rawCaptures : [null];
  const usedNames = new Set();
  const shots = [];
  const errors = [];
  for (let index = 0; index < specs.length; index += 1) {
    const spec = specs[index];
    if (spec !== null && (typeof spec !== 'object' || Array.isArray(spec))) {
      errors.push({
        name: `capture_${index + 1}`,
        message: 'spécification de capture invalide',
      });
      continue;
    }
    const target = spec || {};
    const selector = target.selector ? String(target.selector) : null;
    const rawClip = target.clip && typeof target.clip === 'object' ? target.clip : null;
    if (selector && rawClip) {
      errors.push({
        name: `capture_${index + 1}`,
        message: 'selector et clip sont mutuellement exclusifs',
      });
      continue;
    }
    const padding = target.padding === undefined ? 0 : Number(target.padding);
    if (!Number.isFinite(padding) || padding < 0) {
      errors.push({
        name: `capture_${index + 1}`,
        message: `padding invalide : ${target.padding}`,
      });
      continue;
    }
    const defaultName = selector ? 'element' : rawClip ? 'clip' : 'viewport';
    const baseName = sanitizeCaptureName(target.name, defaultName);
    let name = baseName;
    let suffix = 1;
    while (usedNames.has(name)) {
      suffix += 1;
      name = `${baseName}-${suffix}`;
    }
    usedNames.add(name);
    const filename = explicit
      ? `${recipeName}-${width}-${name}.png`
      : `${recipeName}-${width}.png`;
    const filePath = path.join(outputDir, filename);
    try {
      if (typeof target.prepare === 'function') {
        await target.prepare(page);
      }
      let clip = null;
      if (selector) {
        const locator = page.locator(selector).first();
        await locator.waitFor({ state: 'visible', timeout: 5000 });
        const rect = await locator.evaluate((el) => {
          const r = el.getBoundingClientRect();
          return { x: r.left, y: r.top, width: r.width, height: r.height };
        });
        if (rect.width <= 0 || rect.height <= 0) {
          throw new Error(`élément de taille nulle : ${selector}`);
        }
        clip = {
          x: rect.x - padding,
          y: rect.y - padding,
          width: rect.width + padding * 2,
          height: rect.height + padding * 2,
        };
      } else if (rawClip) {
        const x = Number(rawClip.x);
        const y = Number(rawClip.y);
        const clipWidth = Number(rawClip.width);
        const clipHeight = Number(rawClip.height);
        if (
          ![x, y, clipWidth, clipHeight].every(Number.isFinite) ||
          clipWidth <= 0 ||
          clipHeight <= 0
        ) {
          throw new Error('clip invalide (x, y, width > 0, height > 0 requis)');
        }
        clip = {
          x: x - padding,
          y: y - padding,
          width: clipWidth + padding * 2,
          height: clipHeight + padding * 2,
        };
      }
      if (clip) {
        const viewport = await page.evaluate(() => ({
          width: window.innerWidth,
          height: window.innerHeight,
        }));
        clip = {
          x: Math.max(0, clip.x),
          y: Math.max(0, clip.y),
          width: Math.min(clip.width, viewport.width - Math.max(0, clip.x)),
          height: Math.min(clip.height, viewport.height - Math.max(0, clip.y)),
        };
        if (clip.width <= 0 || clip.height <= 0) {
          throw new Error('clip vide après cadrage viewport');
        }
      }
      const options = { path: filePath, fullPage: false };
      if (clip) options.clip = clip;
      await page.screenshot(options);
      shots.push({
        name,
        path: filePath,
        ...(selector ? { selector } : {}),
        ...(clip ? { clip } : {}),
      });
    } catch (err) {
      errors.push({
        name: `capture_${name}`,
        message: String(err?.message ? err.message : err).split('\n')[0],
      });
    }
  }
  return { shots, errors };
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  if (!Number.isInteger(Number(args.height)) || Number(args.height) <= 0) {
    throw new Error(`hauteur invalide : ${args.height}`);
  }
  const height = Number(args.height);
  const deviceScaleFactor = Number(args.deviceScaleFactor);
  if (!Number.isFinite(deviceScaleFactor) || deviceScaleFactor <= 0) {
    throw new Error(`device-scale-factor invalide : ${args.deviceScaleFactor}`);
  }
  const widths = parseWidths(args.widths);
  const outputDir = path.resolve(
    args.out ||
      path.join(
        '/tmp',
        'console-ui-probe',
        new Date().toISOString().replace(/[:.]/g, '-'),
      ),
  );
  fs.mkdirSync(outputDir, { recursive: true });

  const pw = loadPlaywright();
  const recipe = loadRecipe(args.recipe);
  let browser;
  try {
    browser = await pw.firefox.launch({ headless: true });
  } catch (err) {
    throw new Error(
      'lancement de Firefox Playwright impossible — installer le navigateur : ' +
        'playwright install firefox (paquet Playwright global). ' +
        `Détail : ${String(err.message || err).split('\n')[0]}`,
    );
  }

  const results = [];
  let failedChecks = 0;
  let totalChecks = 0;

  try {
    for (const width of widths) {
      const context = await browser.newContext({
        viewport: { width, height },
        deviceScaleFactor,
      });
      const page = await context.newPage();
      const consoleErrors = [];
      page.on('console', (msg) => {
        if (msg.type() === 'error') consoleErrors.push(msg.text());
      });
      page.on('pageerror', (err) => {
        consoleErrors.push(`pageerror: ${err.message}`);
      });

      let measures = {};
      let checks = [];
      let captures = null;
      try {
        await page.goto(args.baseUrl, { waitUntil: 'networkidle', timeout: 30000 });
        const raw = await recipe({
          page,
          width,
          height,
          baseUrl: args.baseUrl,
          outputDir,
        });
        const normalized = normalizeRecipeResult(raw);
        measures = normalized.measures;
        checks = normalized.checks;
        captures = normalized.captures;
      } catch (err) {
        checks.push({
          name: 'recipe_executed',
          ok: false,
          detail: String(err?.message ? err.message : err).split('\n')[0],
        });
      }

      const captured = await captureScreenshots(
        page,
        args.recipe,
        width,
        outputDir,
        captures,
      );
      for (const error of captured.errors) {
        checks.push({ name: error.name, ok: false, detail: error.message });
      }

      checks.push({
        name: 'no_console_errors',
        ok: consoleErrors.length === 0,
        detail:
          consoleErrors.length === 0
            ? '0 erreur(s) console'
            : `${consoleErrors.length} erreur(s) console : ${consoleErrors
                .slice(0, 2)
                .join(' | ')}`,
      });
      const screenshots = captured.shots;
      const screenshot = screenshots.length > 0 ? screenshots[0].path : null;

      for (const check of checks) {
        totalChecks += 1;
        if (!check.ok) failedChecks += 1;
      }
      results.push({ width, height, measures, checks, screenshot, screenshots });
      await context.close();
    }
  } finally {
    await browser.close();
  }

  const passed = failedChecks === 0;
  const report = {
    recipe: args.recipe,
    baseUrl: args.baseUrl,
    widths,
    height,
    deviceScaleFactor,
    passed,
    totalChecks,
    failedChecks,
    results,
  };

  if (args.json) {
    console.log(JSON.stringify(report, null, 2));
  } else {
    console.log(`console-ui-check — recette « ${args.recipe} » — ${args.baseUrl}`);
    for (const result of results) {
      console.log(`\n[${result.width}x${result.height}]`);
      if (Object.keys(result.measures).length > 0) {
        console.log(`  mesures: ${JSON.stringify(result.measures)}`);
      }
      for (const check of result.checks) {
        const label = check.ok ? 'PASS' : 'FAIL';
        console.log(
          `  ${label} ${check.name}${check.detail ? ` — ${check.detail}` : ''}`,
        );
      }
      const shots = result.screenshots || [];
      if (shots.length <= 1) {
        console.log(`  capture: ${shots[0] ? shots[0].path : '(aucune)'}`);
      } else {
        for (const shot of shots) {
          console.log(`  capture [${shot.name}]: ${shot.path}`);
        }
      }
    }
    console.log(
      `\nRésultat: ${passed ? 'PASS' : 'FAIL'} — ${results.length} largeur(s), ` +
        `${totalChecks} check(s), ${failedChecks} échec(s)`,
    );
  }
  process.exit(passed ? 0 : 1);
}

main().catch((err) => {
  fail(String(err?.message ? err.message : err));
});
