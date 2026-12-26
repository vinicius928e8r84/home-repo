import globals from 'globals';
import tsParser from '@typescript-eslint/parser';
import { correcao, opcoes, saude } from './eslint.config.mjs';

const languageOptions = {
  parser: tsParser,
  ecmaVersion: 'latest',
  sourceType: 'module',
  globals: { ...globals.browser, ...globals.node },
};
const globaisDoRepo = JSON.parse(process.env.FREIOS_ESLINT_GLOBAIS || '[]').map(({ globs, nomes }) => ({
  files: globs,
  languageOptions: { globals: Object.fromEntries(nomes.map(nome => [nome, 'readonly'])) },
}));
const rules = { ...correcao, ...saude };

export default [
  { ignores: ['**/node_modules/**'] },
  { files: ['**/*.js', '**/*.cjs', '**/*.mjs'], languageOptions, linterOptions: opcoes, rules },
  {
    files: ['**/*.ts', '**/*.mts', '**/*.cts'],
    languageOptions,
    linterOptions: opcoes,
    rules: { ...rules, 'no-undef': 'off' },
  },
  ...globaisDoRepo,
];
