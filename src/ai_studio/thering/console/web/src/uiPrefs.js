/**
 * Préférences UI locales de la Console (localStorage, objet JSON extensible).
 *
 * Clé unique contenant un objet JSON destiné à accueillir les options d'interface
 * de ce type (ex. `{"sidebar":{"collapsed":true}}`). Lecture/écriture sûres :
 * clé absente, JSON invalide, forme inattendue ou stockage indisponible →
 * valeurs par défaut, jamais d'exception remontée à l'UI.
 */

export const UI_PREFS_STORAGE_KEY = 'ai-studio.console.ui';

const DEFAULT_PREFS = {
  sidebar: { collapsed: false },
};

function isPlainObject(value) {
  return Boolean(value) && typeof value === 'object' && !Array.isArray(value);
}

function getStorage() {
  try {
    return typeof window === 'undefined' ? null : window.localStorage;
  } catch {
    return null;
  }
}

function defaultPrefs() {
  return { sidebar: { ...DEFAULT_PREFS.sidebar } };
}

/**
 * Lit les préférences UI depuis `localStorage` avec fusion des défauts.
 *
 * Les clés inconnues (top-level ou dans `sidebar`) sont conservées pour rester
 * extensible ; les valeurs de type inattendu retombent sur les défauts.
 */
export function readUiPrefs() {
  const defaults = defaultPrefs();
  const storage = getStorage();
  if (!storage) return defaults;
  let parsed;
  try {
    const raw = storage.getItem(UI_PREFS_STORAGE_KEY);
    if (!raw) return defaults;
    parsed = JSON.parse(raw);
  } catch {
    return defaults;
  }
  if (!isPlainObject(parsed)) return defaults;
  const sidebar = isPlainObject(parsed.sidebar) ? parsed.sidebar : {};
  const collapsed =
    typeof sidebar.collapsed === 'boolean'
      ? sidebar.collapsed
      : DEFAULT_PREFS.sidebar.collapsed;
  return {
    ...parsed,
    sidebar: { ...sidebar, collapsed },
  };
}

/**
 * Écrit un patch dans les préférences UI (fusion d'un niveau dans `sidebar`).
 *
 * Les préférences existantes et les clés inconnues sont préservées ; une
 * erreur de stockage (quota, mode privé) est ignorée silencieusement.
 */
export function writeUiPrefs(patch) {
  const current = readUiPrefs();
  const next = isPlainObject(patch) ? { ...current, ...patch } : { ...current };
  if (isPlainObject(patch?.sidebar)) {
    next.sidebar = {
      ...(isPlainObject(current.sidebar) ? current.sidebar : {}),
      ...patch.sidebar,
    };
  }
  try {
    getStorage()?.setItem(UI_PREFS_STORAGE_KEY, JSON.stringify(next));
  } catch {
    /* stockage indisponible : la préférence reste en mémoire pour la session */
  }
  return next;
}
