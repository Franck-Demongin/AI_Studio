import { spawnSync } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

// Lance Biome depuis la racine du dépôt (configuration `biome.json` racine),
// de façon portable Linux/Windows (pas de `cd` via shell).
const here = path.dirname(fileURLToPath(import.meta.url));
const webDir = path.resolve(here, '..');
const root = path.resolve(webDir, '../../../../..');
const biomeBin = path.join(webDir, 'node_modules', '@biomejs', 'biome', 'bin', 'biome');
const result = spawnSync(
  process.execPath,
  [biomeBin, 'check', ...process.argv.slice(2), '.'],
  { cwd: root, stdio: 'inherit' },
);
process.exit(result.status ?? 1);
