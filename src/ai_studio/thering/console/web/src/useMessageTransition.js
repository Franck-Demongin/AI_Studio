import { useEffect, useRef, useState } from 'react';

const MESSAGE_EXIT_MS = 240;

function prefersReducedMotion() {
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') {
    return false;
  }
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

/** Indique si l'utilisateur demande une réduction des animations. */
export function usePrefersReducedMotion() {
  const [reduced, setReduced] = useState(prefersReducedMotion);
  useEffect(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') {
      return undefined;
    }
    const media = window.matchMedia('(prefers-reduced-motion: reduce)');
    const onChange = (event) => setReduced(Boolean(event.matches));
    media.addEventListener?.('change', onChange);
    return () => media.removeEventListener?.('change', onChange);
  }, []);
  return reduced;
}

/**
 * Garde brièvement la valeur précédente pour l'animation de sortie et expose
 * la valeur courante avec un numéro de version (déclenche l'animation d'entrée).
 */
export function useMessageTransition(value, reduced) {
  const [state, setState] = useState({
    current: value,
    previous: null,
    version: 0,
  });
  const lastValue = useRef(value);

  useEffect(() => {
    if (Object.is(lastValue.current, value)) return undefined;
    lastValue.current = value;
    setState((previous) => ({
      current: value,
      previous: reduced ? null : previous.current,
      version: previous.version + 1,
    }));
    if (reduced) return undefined;
    const timer = setTimeout(() => {
      setState((previous) =>
        previous.previous === null ? previous : { ...previous, previous: null },
      );
    }, MESSAGE_EXIT_MS);
    return () => clearTimeout(timer);
  }, [value, reduced]);

  return state;
}
