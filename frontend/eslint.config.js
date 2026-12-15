import js from "@eslint/js";
import vueTsEslintConfig from "@vue/eslint-config-typescript";
import pluginVue from "eslint-plugin-vue";

export default [
  { ignores: ["dist/**", "node_modules/**"] },
  js.configs.recommended,
  ...pluginVue.configs["flat/recommended"],
  ...vueTsEslintConfig(),
  {
    rules: {
      // Single-word page/component names (App.vue, etc.) are fine here.
      "vue/multi-word-component-names": "off",
    },
  },
];
