// ESLint flat config template for Vue 3 + TypeScript (Vite SPA) (effective-vuejs Item 68)
// npm i -D eslint eslint-plugin-vue @vue/eslint-config-typescript typescript@~6.0.3
import { globalIgnores } from 'eslint/config'
import pluginVue from 'eslint-plugin-vue'
import { defineConfigWithVueTs, vueTsConfigs } from '@vue/eslint-config-typescript'

export default defineConfigWithVueTs(
  { name: 'app/files-to-lint', files: ['**/*.{ts,mts,tsx,vue}'] },
  globalIgnores(['**/dist/**', '**/coverage/**', 'typed-router.d.ts']),
  pluginVue.configs['flat/recommended'],
  vueTsConfigs.recommended,
  {
    name: 'app/rules',
    rules: {
      'vue/no-v-html': 'error',                     // Item 59
      'vue/no-mutating-props': 'error',             // Item 17
      'vue/multi-word-component-names': 'error',    // Item 23
      'vue/require-v-for-key': 'error',             // Item 23
      'vue/no-use-v-if-with-v-for': 'error',        // Item 23
      'vue/no-ref-object-reactivity-loss': 'error', // Item 8
      'vue/no-setup-props-reactivity-loss': 'error',// Item 16
    },
  },
)
