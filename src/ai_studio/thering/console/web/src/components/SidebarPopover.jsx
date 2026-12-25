import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';

/**
 * Pop-up non modale du rail replié de la sidebar (Modèle / Run) — PRD-007/T02.
 *
 * Rendue dans un portail (`document.body`, `position: fixed`) et ancrée à
 * droite du bouton d'ouverture afin de ne pas être rognée par `overflow: hidden`
 * de la sidebar. Fermeture au clic extérieur, à `Échap`, ou via `onClose`.
 */
export default function SidebarPopover({ open, anchorRef, label, onClose, children }) {
  const popupRef = useRef(null);
  const [pos, setPos] = useState(null);

  useEffect(() => {
    if (!open) return undefined;
    const onMouseDown = (event) => {
      if (anchorRef?.current?.contains(event.target)) return;
      if (popupRef.current?.contains(event.target)) return;
      onClose?.();
    };
    const onKeyDown = (event) => {
      if (event.key === 'Escape') onClose?.();
    };
    document.addEventListener('mousedown', onMouseDown);
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('mousedown', onMouseDown);
      document.removeEventListener('keydown', onKeyDown);
    };
  }, [open, anchorRef, onClose]);

  useLayoutEffect(() => {
    if (!open) {
      setPos(null);
      return undefined;
    }
    const place = () => {
      const rect = anchorRef?.current?.getBoundingClientRect();
      const popup = popupRef.current?.getBoundingClientRect();
      if (!rect || !popup) return;
      const margin = 8;
      const left = Math.max(
        margin,
        Math.min(rect.right + margin, window.innerWidth - popup.width - margin),
      );
      const top = Math.max(
        margin,
        Math.min(rect.top, window.innerHeight - popup.height - margin),
      );
      setPos((previous) => {
        if (previous && previous.left === left && previous.top === top) {
          return previous;
        }
        return { left, top };
      });
    };
    place();
    window.addEventListener('resize', place);
    window.addEventListener('scroll', place, true);
    return () => {
      window.removeEventListener('resize', place);
      window.removeEventListener('scroll', place, true);
    };
  }, [open, anchorRef]);

  if (!open || typeof document === 'undefined') return null;

  return createPortal(
    <div
      ref={popupRef}
      className="sidebar-popover"
      role="dialog"
      aria-label={label}
      style={{
        left: `${pos ? pos.left : 0}px`,
        top: `${pos ? pos.top : 0}px`,
        visibility: pos ? 'visible' : 'hidden',
      }}
    >
      {children}
    </div>,
    document.body,
  );
}
