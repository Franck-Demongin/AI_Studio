import { useEffect, useId, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Check, ChevronDown } from '../icons.js';
import Tooltip from './Tooltip.jsx';

/**
 * Select custom accessible (déclencheur + popup listbox) — PRD-029 review IRL.
 *
 * Remplace les `<select>` natifs pour un rendu homogène : items espacés,
 * séparateurs optionnels, icônes/pastilles de couleur, coche de sélection et
 * navigation clavier (flèches, Home/End, Entrée/Espace, Échap).
 *
 * La popup est rendue dans un portail (`document.body`, position fixe) afin de
 * ne pas être rognée par un conteneur défilant/`overflow: hidden` (sidebar).
 */
export default function Select({
  id,
  value,
  options = [],
  onChange,
  disabled = false,
  tooltip = '',
  ariaLabel = '',
  placeholder = 'Sélectionner…',
  className = '',
}) {
  const generatedId = useId();
  const selectId = id || `select-${generatedId}`;
  const listId = `${selectId}-listbox`;
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);
  const [popupPos, setPopupPos] = useState(null);
  const rootRef = useRef(null);
  const triggerRef = useRef(null);
  const listRef = useRef(null);

  const normalized = Array.isArray(options) ? options : [];
  const selectedIndex = normalized.findIndex((option) => option.value === value);
  const selected = selectedIndex >= 0 ? normalized[selectedIndex] : null;

  useEffect(() => {
    if (disabled) setOpen(false);
  }, [disabled]);

  useEffect(() => {
    if (!open) return undefined;
    const onMouseDown = (event) => {
      const inTrigger = rootRef.current?.contains(event.target);
      const inPopup = listRef.current?.contains(event.target);
      if (!inTrigger && !inPopup) {
        setOpen(false);
      }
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

  useEffect(() => {
    if (!open) return undefined;
    const updatePosition = () => {
      const rect = triggerRef.current?.getBoundingClientRect();
      if (!rect) return;
      setPopupPos({
        left: rect.left,
        top: rect.bottom + 4,
        minWidth: rect.width,
      });
    };
    updatePosition();
    window.addEventListener('resize', updatePosition);
    window.addEventListener('scroll', updatePosition, true);
    return () => {
      window.removeEventListener('resize', updatePosition);
      window.removeEventListener('scroll', updatePosition, true);
    };
  }, [open]);

  useEffect(() => {
    if (open && listRef.current) listRef.current.focus();
  }, [open]);

  const enabledIndexes = normalized
    .map((option, index) => (option.disabled ? -1 : index))
    .filter((index) => index >= 0);

  const openList = (direction = 1) => {
    if (disabled || enabledIndexes.length === 0) return;
    let initial = selectedIndex;
    if (initial < 0 || normalized[initial]?.disabled) {
      initial =
        direction > 0 ? enabledIndexes[0] : enabledIndexes[enabledIndexes.length - 1];
    }
    setActiveIndex(initial);
    setOpen(true);
  };

  const closeList = (restoreFocus = false) => {
    setOpen(false);
    if (restoreFocus) triggerRef.current?.focus();
  };

  const selectOption = (option) => {
    if (!option || option.disabled) return;
    closeList(true);
    if (option.value !== value) onChange?.(option.value, option);
  };

  const moveActive = (direction) => {
    if (enabledIndexes.length === 0) return;
    const currentPos = enabledIndexes.indexOf(activeIndex);
    let nextPos;
    if (currentPos < 0) nextPos = direction > 0 ? 0 : enabledIndexes.length - 1;
    else {
      nextPos =
        (currentPos + direction + enabledIndexes.length) % enabledIndexes.length;
    }
    setActiveIndex(enabledIndexes[nextPos]);
  };

  const onTriggerKeyDown = (event) => {
    if (disabled) return;
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      if (open) moveActive(event.key === 'ArrowDown' ? 1 : -1);
      else openList(event.key === 'ArrowDown' ? 1 : -1);
    } else if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      if (open) closeList(true);
      else openList(1);
    } else if (event.key === 'Escape') {
      closeList(true);
    }
  };

  const onListKeyDown = (event) => {
    if (event.key === 'ArrowDown') {
      event.preventDefault();
      moveActive(1);
    } else if (event.key === 'ArrowUp') {
      event.preventDefault();
      moveActive(-1);
    } else if (event.key === 'Home') {
      event.preventDefault();
      if (enabledIndexes.length) setActiveIndex(enabledIndexes[0]);
    } else if (event.key === 'End') {
      event.preventDefault();
      if (enabledIndexes.length)
        setActiveIndex(enabledIndexes[enabledIndexes.length - 1]);
    } else if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      const option = normalized[activeIndex];
      if (option) selectOption(option);
    } else if (event.key === 'Escape') {
      event.preventDefault();
      closeList(true);
    } else if (event.key === 'Tab') {
      closeList(false);
    }
  };

  const iconOf = (option) => {
    if (!option) return null;
    if (option.color) {
      return (
        <span
          className="select-dot"
          style={{ background: option.color }}
          aria-hidden="true"
        />
      );
    }
    if (option.icon) {
      const Icon = option.icon;
      return <Icon size={13} className="select-icon" aria-hidden="true" />;
    }
    return null;
  };

  const hasIcons = normalized.some((option) => option.icon || option.color);

  return (
    <Tooltip content={tooltip}>
      <div className={`select ${className}`} ref={rootRef}>
        <button
          ref={triggerRef}
          id={selectId}
          type="button"
          className={`select-trigger ${open ? 'open' : ''}`}
          role="combobox"
          aria-haspopup="listbox"
          aria-expanded={open}
          aria-controls={listId}
          aria-label={ariaLabel || undefined}
          disabled={disabled}
          data-value={value ?? ''}
          onClick={() => {
            if (disabled) return;
            if (open) closeList(true);
            else openList(1);
          }}
          onKeyDown={onTriggerKeyDown}
        >
          {selected ? iconOf(selected) : null}
          <span className="select-value">
            {selected ? selected.label : placeholder}
          </span>
          {selected?.hint ? (
            <span className="select-value-hint">{selected.hint}</span>
          ) : null}
          <ChevronDown size={14} className="select-chevron" aria-hidden="true" />
        </button>
        {open
          ? createPortal(
              <div
                ref={listRef}
                id={listId}
                className="select-popup"
                role="listbox"
                tabIndex={-1}
                style={
                  popupPos
                    ? {
                        left: `${popupPos.left}px`,
                        top: `${popupPos.top}px`,
                        minWidth: `${popupPos.minWidth}px`,
                      }
                    : undefined
                }
                aria-label={ariaLabel || title || undefined}
                aria-activedescendant={
                  activeIndex >= 0 ? `${selectId}-option-${activeIndex}` : undefined
                }
                onKeyDown={onListKeyDown}
              >
                <div className="select-options">
                  {normalized.map((option, index) => {
                    const isSelected = option.value === value;
                    const isActive = index === activeIndex;
                    const optionButton = (
                      <button
                        id={`${selectId}-option-${index}`}
                        type="button"
                        role="option"
                        className={`select-option ${isSelected ? 'selected' : ''} ${
                          isActive ? 'active' : ''
                        }`}
                        aria-selected={isSelected}
                        disabled={Boolean(option.disabled)}
                        data-value={option.value}
                        onMouseEnter={() => {
                          if (!option.disabled) setActiveIndex(index);
                        }}
                        onClick={() => selectOption(option)}
                      >
                        {hasIcons ? (
                          <span className="select-option-icon">
                            {iconOf(option) || <span className="select-icon-space" />}
                          </span>
                        ) : null}
                        <span className="select-option-label">
                          {option.label}
                          {option.hint ? (
                            <span className="select-option-hint">{option.hint}</span>
                          ) : null}
                        </span>
                        {isSelected ? (
                          <Check
                            size={13}
                            className="select-check"
                            aria-hidden="true"
                          />
                        ) : null}
                      </button>
                    );
                    return (
                      <div key={option.value} className="select-item-wrap">
                        {option.separatorBefore && index > 0 ? (
                          <hr className="select-separator" />
                        ) : null}
                        {option.tooltip ? (
                          <Tooltip
                            content={
                              <span className="tooltip-summary">{option.tooltip}</span>
                            }
                          >
                            {optionButton}
                          </Tooltip>
                        ) : (
                          optionButton
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>,
              document.body,
            )
          : null}
      </div>
    </Tooltip>
  );
}
