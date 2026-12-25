import js from '@eslint/js';
import prettier from 'eslint-config-prettier';
import globals from 'globals';
import tseslint from 'typescript-eslint';

export default tseslint.config(
  { ignores: ['dist', 'playwright-report', 'test-results'] },
  js.configs.recommended,
  tseslint.configs.strict,
  { files: ['src/**'], languageOptions: { globals: globals.browser } },
  { files: ['e2e/**', '*.config.*'], languageOptions: { globals: globals.node } },
  // Playwright's fixtures without dependencies are written with an empty pattern.
  { files: ['e2e/**'], rules: { 'no-empty-pattern': 'off' } },
  prettier,
);
