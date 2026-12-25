import { useEffect, useId, useLayoutEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';

/**
 * Infobulle custom (portail, bordure complète, position clampée au viewport).
 * Remplace l'infobulle native `title` des cellules de l'Historique — PRD-002.
 */
export default function Tooltip({ text, className = '', children }) {
  const [anchorRect, setAnchorRect] = useState(null);
  const [position, setPosition] = useState(null);
  const anchorRef = useRef(null);
  const tipRef = useRef(null);
  const id = useId();

  const show = () => {
    const rect = anchorRef.current?.getBoundingClientRect();
    if (!rect) return;
    setAnchorRect({
      left: rect.left,
      top: rect.top,
      bottom: rect.bottom,
    });
    setPosition(null);
  };
  const hide = () => {
    setAnchorRect(null);
    setPosition(null);
  };

  useLayoutEffect(() => {
    if (!anchorRect || !tipRef.current) return;
    const tip = tipRef.current.getBoundingClientRect();
    const margin = 8;
    const left = Math.max(
      margin,
      Math.min(anchorRect.left, window.innerWidth - tip.width - margin),
    );
    const below = anchorRect.bottom + 6;
    const top =
      below + tip.height + margin > window.innerHeight
        ? Math.max(margin, anchorRect.top - tip.height - 6)
        : below;
    setPosition({ left, top });
  }, [anchorRect]);

  useEffect(() => {
    if (!anchorRect) return undefined;
    const onScroll = () => hide();
    window.addEventListener('scroll', onScroll, true);
    window.addEventListener('resize', onScroll);
    return () => {
      window.removeEventListener('scroll', onScroll, true);
      window.removeEventListener('resize', onScroll);
    };
  }, [anchorRect]);

  return (
    <>
      <span
        ref={anchorRef}
        className={`tooltip-anchor ${className}`}
        tabIndex={0}
        aria-describedby={anchorRect ? id : undefined}
        onMouseEnter={show}
        onMouseLeave={hide}
        onFocus={show}
        onBlur={hide}
        onKeyDown={(event) => {
          if (event.key === 'Escape') hide();
        }}
      >
        {children}
      </span>
      {text && anchorRect && typeof document !== 'undefined'
        ? createPortal(
            <div
              ref={tipRef}
              id={id}
              role="tooltip"
              className="tooltip-box"
              style={{
                left: position?.left ?? 0,
                top: position?.top ?? 0,
                visibility: position ? 'visible' : 'hidden',
              }}
            >
              {text}
            </div>,
            document.body,
          )
        : null}
    </>
  );
}
