import {
  cloneElement,
  isValidElement,
  useCallback,
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
} from 'react';
import { createPortal } from 'react-dom';

// Une seule infobulle ouverte à la fois (évite les doublons des triggers
// imbriqués, ex. pastille serveur + pastille provider).
let activeTooltipClose = null;

/**
 * Infobulle unifiée de la Console — PRD-004.
 *
 * Rend le contenu dans un portail (`document.body`, `position: fixed`) :
 * bord gauche relatif à la position du curseur au survol (ou au trigger en
 * focus clavier), puis clampé au viewport ; ouvert au survol souris (délai
 * court) et au focus clavier,
 * fermé au `mouseleave`/blur/Échap. L'unique enfant est cloné pour recevoir
 * `ref`, les gestionnaires d'événements et `aria-describedby` — aucun nœud DOM
 * supplémentaire n'est ajouté. Styles : `.tooltip` dans `styles.css`.
 */
export default function Tooltip({
  content,
  children,
  delay = 200,
  gap = 8,
  margin = 8,
}) {
  const tooltipId = `tooltip-${useId().replace(/:/g, '')}`;
  const triggerRef = useRef(null);
  const tooltipRef = useRef(null);
  const timerRef = useRef(null);
  const pointerRef = useRef(null);
  const anchorRef = useRef(null);
  const [open, setOpen] = useState(false);
  const [pos, setPos] = useState(null);

  const hasContent = content !== null && content !== undefined && content !== '';
  const child = isValidElement(children) ? children : null;

  const clearTimer = useCallback(() => {
    if (timerRef.current !== null) {
      clearTimeout(timerRef.current);
      timerRef.current = null;
    }
  }, []);

  const close = useCallback(() => {
    clearTimer();
    setOpen(false);
    setPos(null);
  }, [clearTimer]);

  const openNow = useCallback(() => {
    clearTimer();
    anchorRef.current = null; // focus clavier : ancrage au trigger
    if (hasContent) setOpen(true);
  }, [clearTimer, hasContent]);

  const openDelayed = useCallback(() => {
    if (!hasContent || open || timerRef.current !== null) return;
    timerRef.current = setTimeout(() => {
      timerRef.current = null;
      // Survol souris : ancrage relatif à la position du curseur.
      anchorRef.current = pointerRef.current ? pointerRef.current.x : null;
      setOpen(true);
    }, delay);
  }, [delay, hasContent, open]);

  useEffect(() => clearTimer, [clearTimer]);

  useEffect(() => {
    if (!open) return undefined;
    if (activeTooltipClose && activeTooltipClose !== close) {
      activeTooltipClose();
    }
    activeTooltipClose = close;
    return () => {
      if (activeTooltipClose === close) activeTooltipClose = null;
    };
  }, [open, close]);

  useEffect(() => {
    if (!open) return undefined;
    const onKeyDown = (event) => {
      if (event.key === 'Escape') close();
    };
    document.addEventListener('keydown', onKeyDown);
    return () => document.removeEventListener('keydown', onKeyDown);
  }, [open, close]);

  const computePosition = useCallback(() => {
    const trigger = triggerRef.current;
    const tip = tooltipRef.current;
    if (!trigger || !tip) return;
    const triggerRect = trigger.getBoundingClientRect();
    const tipRect = tip.getBoundingClientRect();
    const vw = window.innerWidth;
    const vh = window.innerHeight;

    let top = triggerRect.bottom + gap;
    if (top + tipRect.height > vh - margin) {
      const above = triggerRect.top - gap - tipRect.height;
      top = above >= margin ? above : Math.max(margin, vh - tipRect.height - margin);
    }
    // Survol : bord gauche de l'infobulle relatif au curseur (+ petit gap à
    // droite du pointeur). Focus clavier : ancrage au bord gauche du trigger.
    // Clamp viewport pour conserver la marge droite si la place manque.
    let left = anchorRef.current != null ? anchorRef.current + gap : triggerRect.left;
    left = Math.max(margin, Math.min(left, vw - tipRect.width - margin));
    top = Math.max(margin, Math.min(top, vh - tipRect.height - margin));
    setPos((previous) => {
      if (previous && previous.top === top && previous.left === left) {
        return previous;
      }
      return { top, left };
    });
  }, [gap, margin]);

  // biome-ignore lint/correctness/useExhaustiveDependencies: content déclenche un recalcul de position si la largeur change
  useLayoutEffect(() => {
    if (!open) return undefined;
    computePosition();
    const onUpdate = () => computePosition();
    window.addEventListener('resize', onUpdate);
    window.addEventListener('scroll', onUpdate, true);
    return () => {
      window.removeEventListener('resize', onUpdate);
      window.removeEventListener('scroll', onUpdate, true);
    };
  }, [open, computePosition, content]);

  if (!child) return children;

  const childRef = child.props.ref;
  const setTriggerRef = (node) => {
    triggerRef.current = node;
    if (typeof childRef === 'function') childRef(node);
    else if (childRef && typeof childRef === 'object') childRef.current = node;
  };

  const compose = (original, handler) => (event) => {
    original?.(event);
    handler(event);
  };

  const describedBy = child.props['aria-describedby'];
  const mergedDescribedBy = open
    ? [describedBy, tooltipId].filter(Boolean).join(' ')
    : describedBy;

  const trigger = cloneElement(child, {
    ref: setTriggerRef,
    'aria-describedby': mergedDescribedBy || undefined,
    onMouseEnter: compose(child.props.onMouseEnter, (event) => {
      pointerRef.current = { x: event.clientX, y: event.clientY };
      openDelayed();
    }),
    onMouseMove: compose(child.props.onMouseMove, (event) => {
      pointerRef.current = { x: event.clientX, y: event.clientY };
    }),
    onMouseLeave: compose(child.props.onMouseLeave, close),
    onFocus: compose(child.props.onFocus, (event) => {
      if (event.target === event.currentTarget) openNow();
    }),
    onBlur: compose(child.props.onBlur, (event) => {
      if (event.target === event.currentTarget) close();
    }),
  });

  return (
    <>
      {trigger}
      {open && typeof document !== 'undefined'
        ? createPortal(
            <div
              ref={tooltipRef}
              id={tooltipId}
              role="tooltip"
              className="tooltip"
              style={{
                top: `${pos ? pos.top : 0}px`,
                left: `${pos ? pos.left : 0}px`,
                visibility: pos ? 'visible' : 'hidden',
              }}
            >
              {typeof content === 'string'
                ? content.split('\n').map((line, index) => (
                    // biome-ignore lint/suspicious/noArrayIndexKey: lignes ordonnées avec doublons possibles
                    <span key={index} className="tooltip-line">
                      {line || '\u00a0'}
                    </span>
                  ))
                : content}
            </div>,
            document.body,
          )
        : null}
    </>
  );
}
