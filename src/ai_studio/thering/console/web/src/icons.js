import {
  Activity,
  Check,
  ChevronDown,
  ChevronRight,
  Circle,
  CircleCheck,
  CircleMinus,
  CircleX,
  Clock3,
  FileText,
  History,
  Flag,
  Hourglass,
  Megaphone,
  MessageSquare,
  Search,
  Send,
  Skull,
  Square,
  Sunrise,
  TriangleAlert,
  Wrench,
  X,
} from 'lucide-react';

export const STATE_ICONS = {
  active: Activity,
  waiting_timer: Clock3,
  waiting_fallback: Hourglass,
  attente: Hourglass,
  dead: Skull,
  error: TriangleAlert,
};

export const MISSION_ICONS = {
  none: CircleMinus,
  satisfied: CircleCheck,
  unsatisfied: CircleX,
};

export function runStateIcon(variant) {
  if (variant === 'running') return Activity;
  if (variant === 'interrupted') return TriangleAlert;
  if (variant === 'pass') return CircleCheck;
  if (variant === 'fail' || variant === 'abort' || variant === 'invalid') {
    return CircleX;
  }
  return CircleMinus;
}

export function stateIcon(state) {
  return STATE_ICONS[state] || Circle;
}

export function missionIcon(agent) {
  if (!agent || !agent.artifact_seen) return MISSION_ICONS.none;
  return agent.mission_satisfied
    ? MISSION_ICONS.satisfied
    : MISSION_ICONS.unsatisfied;
}

/** Icône Lucide d'une entrée de fil (le texte de fil est débarrassé de l'emoji). */
export function feedIcon(entry) {
  if (entry.kind === 'supervisor') {
    if (String(entry.text || '').startsWith('📨')) return Send;
    if (String(entry.text || '').includes('arrêt demandé')) return Square;
    return Megaphone;
  }
  const map = {
    wake: Sunrise,
    tool: Wrench,
    post: MessageSquare,
    end: Square,
    error: TriangleAlert,
    death: Skull,
    artifact: FileText,
    mission: CircleCheck,
    mission_lost: CircleX,
  };
  return map[entry.kind] || Circle;
}

const EMOJI_PREFIX = /^(?:📬|⏹|⚠️|💀|📄|✏️|✅|⚙️|📨)\s*/u;

/** Texte d'une entrée de fil sans l'emoji de tête (l'icône Lucide le remplace). */
export function feedText(entry) {
  return String(entry.text || '').replace(EMOJI_PREFIX, '');
}

// Icônes utilitaires (en-tête/panneaux), réexportées pour un point unique.
export { Activity, Circle, Radio } from 'lucide-react';
export {
  Bot,
  Brain,
  Check,
  ChevronDown,
  ChevronRight,
  CircleCheck,
  CircleMinus,
  CircleX,
  FileText,
  History,
  MessageSquare,
  Search,
  Skull,
  Square,
  TriangleAlert,
  Wrench,
  X,
} from 'lucide-react';
