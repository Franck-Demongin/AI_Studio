import { X } from 'lucide-react';
import Tooltip from './Tooltip.jsx';

/**
 * Icône discrète de désélection du test sélectionné (fiche Test).
 *
 * Désélectionne le test et revient au Hero ; verrouillée pendant un run.
 */
export default function DeselectTestButton({ disabled = false, onDeselect }) {
  return (
    <Tooltip
      content={
        disabled
          ? 'Run en cours — désélection verrouillée'
          : "Désélectionner le test et revenir à l'accueil"
      }
    >
      <button
        type="button"
        className="scenario-deselect"
        aria-label="Désélectionner le test"
        onClick={onDeselect}
        disabled={disabled}
      >
        <X size={16} aria-hidden="true" />
      </button>
    </Tooltip>
  );
}
