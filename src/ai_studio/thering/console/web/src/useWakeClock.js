import { useEffect, useState } from 'react';
import { isWaitingForWake } from './lib.js';

/**
 * Horloge partagée (1 s) pour le compte à rebours du réveil, active uniquement
 * quand un agent attend un réveil planifié **pendant** un run live.
 *
 * @param {Array<object>} agents Agents du run (modèle de vue).
 * @param {boolean} live Run actif (stream ouvert) ; sinon l'horloge reste figée.
 * @returns {number} Horodatage courant (ms), rafraîchi chaque seconde si actif.
 */
export function useWakeClock(agents, live) {
  const active = Boolean(
    live && (agents || []).some((agent) => isWaitingForWake(agent)),
  );
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return undefined;
    setNow(Date.now());
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [active]);
  return now;
}
