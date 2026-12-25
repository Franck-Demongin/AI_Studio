import { afterEach, describe, expect, it, vi } from 'vitest';
import { readUiPrefs, UI_PREFS_STORAGE_KEY, writeUiPrefs } from './uiPrefs.js';

afterEach(() => {
  window.localStorage.clear();
  vi.restoreAllMocks();
});

describe('uiPrefs', () => {
  it('retourne les défauts quand la clé est absente', () => {
    expect(readUiPrefs()).toEqual({ sidebar: { collapsed: false } });
  });

  it('écrit et relit l’état replié dans un objet JSON', () => {
    const written = writeUiPrefs({ sidebar: { collapsed: true } });
    expect(written).toEqual({ sidebar: { collapsed: true } });
    expect(JSON.parse(window.localStorage.getItem(UI_PREFS_STORAGE_KEY))).toEqual({
      sidebar: { collapsed: true },
    });
    expect(readUiPrefs()).toEqual({ sidebar: { collapsed: true } });
  });

  it('tolère un JSON invalide, une forme inattendue ou un type erroné', () => {
    window.localStorage.setItem(UI_PREFS_STORAGE_KEY, '{pas du json');
    expect(readUiPrefs()).toEqual({ sidebar: { collapsed: false } });
    window.localStorage.setItem(UI_PREFS_STORAGE_KEY, '[]');
    expect(readUiPrefs()).toEqual({ sidebar: { collapsed: false } });
    window.localStorage.setItem(
      UI_PREFS_STORAGE_KEY,
      JSON.stringify({ sidebar: { collapsed: 'oui' } }),
    );
    expect(readUiPrefs()).toEqual({ sidebar: { collapsed: false } });
  });

  it('préserve les clés inconnues (structure extensible)', () => {
    window.localStorage.setItem(
      UI_PREFS_STORAGE_KEY,
      JSON.stringify({
        sidebar: { collapsed: true, width: 320 },
        history: { filter: 'pass' },
      }),
    );
    expect(readUiPrefs()).toEqual({
      sidebar: { collapsed: true, width: 320 },
      history: { filter: 'pass' },
    });
    writeUiPrefs({ sidebar: { collapsed: false } });
    expect(JSON.parse(window.localStorage.getItem(UI_PREFS_STORAGE_KEY))).toEqual({
      sidebar: { collapsed: false, width: 320 },
      history: { filter: 'pass' },
    });
  });

  it('ne lève pas quand localStorage est indisponible', () => {
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new Error('indisponible');
    });
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new Error('quota');
    });
    expect(() => readUiPrefs()).not.toThrow();
    expect(readUiPrefs()).toEqual({ sidebar: { collapsed: false } });
    expect(() => writeUiPrefs({ sidebar: { collapsed: true } })).not.toThrow();
  });
});
