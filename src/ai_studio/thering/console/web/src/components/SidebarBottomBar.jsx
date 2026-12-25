import { History } from '../icons.js';
import Tooltip from './Tooltip.jsx';

/**
 * Bottom bar sticky de la sidebar : icônes d'action transverses (PRD-002/T02).
 * L'icône Historique ouvre la vue Historique (hors onglets du run courant).
 * D'autres icônes (settings) viendront plus tard.
 */
export default function SidebarBottomBar({ historyActive = false, onHistory }) {
  return (
    <nav className="sidebar-bottom-bar" aria-label="Actions de la barre latérale">
      <Tooltip content="Historique des runs">
        <button
          type="button"
          className={`sidebar-bar-btn ${historyActive ? 'on' : ''}`}
          aria-label="Historique"
          aria-current={historyActive ? 'page' : undefined}
          onClick={onHistory}
        >
          <History size={16} aria-hidden="true" />
        </button>
      </Tooltip>
    </nav>
  );
}
