import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import RunSettings from './RunSettings.jsx';
import Select from './Select.jsx';

/**
 * Ligne de sélection d'un test dans la fiche Test — PRD-006/T04.
 *
 * Intercalée entre le titre du test et le contenu de la fiche : sélecteur de
 * tests + bouton `option` ouvrant une pop-up (portail, fermeture clic extérieur
 * ou Échap) avec les réglages de lancement (réveil, dry-run, durée dry-run).
 * Tous les champs sont désactivés pendant un run (`disabled`).
 */
export default function TestSelectionBar({
  form,
  onChange,
  disabled = false,
  scenarioOptions = [],
}) {
  const [open, setOpen] = useState(false);
  const [pos, setPos] = useState(null);
  const anchorRef = useRef(null);
  const popupRef = useRef(null);

  useEffect(() => {
    if (disabled) setOpen(false);
  }, [disabled]);

  useEffect(() => {
    if (!open) return undefined;
    const onMouseDown = (event) => {
      if (anchorRef.current?.contains(event.target)) return;
      if (popupRef.current?.contains(event.target)) return;
      setOpen(false);
    };
    const onKeyDown = (event) => {
      if (event.key === 'Escape') setOpen(false);
    };
    document.addEventListener('mousedown', onMouseDown);
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('mousedown', onMouseDown);
      document.removeEventListener('keydown', onKeyDown);
    };
  }, [open]);

  useLayoutEffect(() => {
    if (!open) return undefined;
    const place = () => {
      const rect = anchorRef.current?.getBoundingClientRect();
      const popup = popupRef.current?.getBoundingClientRect();
      if (!rect || !popup) return;
      const margin = 8;
      const left = Math.max(
        margin,
        Math.min(rect.left, window.innerWidth - popup.width - margin),
      );
      let top = rect.bottom + 6;
      if (top + popup.height > window.innerHeight - margin) {
        top = Math.max(margin, rect.top - 6 - popup.height);
      }
      setPos({ left, top });
    };
    place();
    window.addEventListener('resize', place);
    window.addEventListener('scroll', place, true);
    return () => {
      window.removeEventListener('resize', place);
      window.removeEventListener('scroll', place, true);
    };
  }, [open]);

  return (
    <div className="test-selection-bar">
      <div className="form-row">
        <label htmlFor="test-select">test</label>
        <Select
          id="test-select"
          value={form.test_id}
          disabled={disabled}
          onChange={(value) => onChange({ ...form, test_id: value })}
          options={scenarioOptions}
          ariaLabel="test"
          className="select-scenario"
        />
      </div>
      <div className="option-anchor" ref={anchorRef}>
        <button
          type="button"
          className="option-btn"
          aria-haspopup="dialog"
          aria-expanded={open}
          disabled={disabled}
          onClick={() => setOpen((value) => !value)}
        >
          option
        </button>
      </div>
      {open && typeof document !== 'undefined'
        ? createPortal(
            <div
              ref={popupRef}
              className="option-popover"
              role="dialog"
              aria-label="Options du test"
              style={{
                left: `${pos ? pos.left : 0}px`,
                top: `${pos ? pos.top : 0}px`,
                visibility: pos ? 'visible' : 'hidden',
              }}
            >
              <RunSettings form={form} onChange={onChange} disabled={disabled} />
            </div>,
            document.body,
          )
        : null}
    </div>
  );
}
