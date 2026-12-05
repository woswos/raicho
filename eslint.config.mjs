import javascript from '@eslint/js';
import { defineConfig } from 'eslint/config';
import prettierConfig from 'eslint-config-prettier/flat';
import globals from 'globals';
import typescriptEslint from 'typescript-eslint';

const storageNames = '/^(localStorage|sessionStorage|indexedDB|caches|serviceWorker|getDirectory)$/';
const singleLetterName = '^[A-Za-z]$';
// naming-convention has no selector for the parameters of a signature without a body.
const singleLetterSignatureParameters = {
  selector: [
    'TSFunctionType',
    'TSConstructorType',
    'TSCallSignatureDeclaration',
    'TSConstructSignatureDeclaration',
    'TSMethodSignature',
  ]
    .map((signature) => `${signature} > Identifier.params[name=/${singleLetterName}/]`)
    .join(', '),
  message: 'Single-letter names break the naming rule.',
};
const rawHtmlSinks =
  '/^(innerHTML|outerHTML|insertAdjacentHTML|createContextualFragment|parseFromString|setHTMLUnsafe|parseHTMLUnsafe)$/';

export default defineConfig(
  {
    ignores: [
      '**/.git/**',
      '**/node_modules/**',
      '**/target/**',
      '**/dist/**',
      'assets/brand/references/**',
      '**/*validator_generated.js',
    ],
  },
  {
    files: ['**/*.{js,mjs,cjs}'],
    extends: [javascript.configs.recommended],
  },
  {
    // The naming rule allows no single-letter names. A bare _ marks a value that is never read.
    files: ['**/*.{js,mjs,cjs,ts,tsx,mts,cts}'],
    rules: {
      'id-length': ['error', { min: 2, exceptions: ['_'] }],
    },
  },
  {
    files: ['assets/brand/showcase/*.js'],
    languageOptions: {
      sourceType: 'script',
      globals: globals.browser,
    },
  },
  {
    files: ['**/*.config.{js,mjs,cjs}'],
    languageOptions: {
      globals: globals.node,
    },
  },
  {
    files: ['**/*.{ts,tsx,mts,cts}'],
    extends: [javascript.configs.recommended, typescriptEslint.configs.recommendedTypeChecked],
    languageOptions: {
      parserOptions: {
        projectService: true,
        tsconfigRootDir: process.cwd(),
      },
    },
    rules: {
      // id-length skips declarations that exist only in TypeScript, such as interfaces, type aliases, and enums.
      '@typescript-eslint/naming-convention': [
        'error',
        {
          selector: ['typeLike', 'enumMember', 'typeProperty', 'typeMethod', 'parameter', 'parameterProperty'],
          format: null,
          custom: { regex: singleLetterName, match: false },
        },
      ],
      'no-restricted-syntax': ['error', singleLetterSignatureParameters],
    },
  },
  {
    files: ['web/src/**/*.{ts,tsx}'],
    rules: {
      // Mail must not persist in the browser, so the client never uses browser storage.
      'no-restricted-globals': ['error', 'localStorage', 'sessionStorage', 'indexedDB', 'caches'],
      // This list replaces the TypeScript block's, so it repeats the signature parameter check.
      'no-restricted-syntax': [
        'error',
        singleLetterSignatureParameters,
        {
          selector: [
            `MemberExpression[property.name=${storageNames}]`,
            `MemberExpression[computed=true][property.value=${storageNames}]`,
            `ObjectPattern > Property[key.name=${storageNames}]`,
            `ObjectPattern > Property[key.value=${storageNames}]`,
          ].join(', '),
          message: 'Mail must not persist in the browser.',
        },
        // Mail text renders as JSX text, which Preact escapes, so the client has no raw HTML sink.
        {
          selector: [
            "JSXAttribute[name.name='dangerouslySetInnerHTML']",
            "Property[key.name='dangerouslySetInnerHTML']",
            "Property[key.value='dangerouslySetInnerHTML']",
          ].join(', '),
          message: 'Render mail text as JSX text instead of raw HTML.',
        },
        {
          selector: [
            `MemberExpression[property.name=${rawHtmlSinks}]`,
            `MemberExpression[computed=true][property.value=${rawHtmlSinks}]`,
          ].join(', '),
          message: 'Render mail text as JSX text instead of raw HTML.',
        },
        {
          selector: [
            'CallExpression > MemberExpression.callee',
            ":matches([object.name='document'], [object.property.name='document'], [object.property.value='document'])",
            ':matches([property.name=/^(write|writeln)$/], [property.value=/^(write|writeln)$/])',
          ].join(''),
          message: 'Render mail text as JSX text instead of raw HTML.',
        },
      ],
    },
  },
  prettierConfig,
);
