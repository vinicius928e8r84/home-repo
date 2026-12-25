import { spawnSync } from 'node:child_process';

const PASTA = '.githooks';
const git = (...args) => spawnSync('git', args, { encoding: 'utf8' });
const dizer = texto => process.stdout.write(`ganchos: ${texto}\n`);

function ligar() {
  const atual = git('config', '--get', 'core.hooksPath').stdout.trim();
  if (atual === PASTA) {
    dizer('já estavam ligados, nada mudou');
    return;
  }
  const feito = git('config', 'core.hooksPath', PASTA);
  if (feito.status !== 0) {
    process.stderr.write(`ganchos: não consegui ligar: ${feito.stderr}\n`);
    process.exitCode = 1;
    return;
  }
  dizer(`ligados em ${PASTA}${atual ? ` (antes: ${atual})` : ''}`);
}

if (git('rev-parse', '--git-dir').status === 0) ligar();
else dizer('esta pasta não é um repositório git, nada a ligar');
