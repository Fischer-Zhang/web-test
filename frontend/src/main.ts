import "./style.css";

import { createPinia } from "pinia";
import { createApp } from "vue";

import App from "./App.vue";
import router from "./router";

// Element Plus components and their CSS are registered per-component by the
// unplugin-auto-import / unplugin-vue-components plugins (vite.config.ts),
// not with a global app.use(ElementPlus) -- keeps the production bundle
// scoped to what each page actually uses as more pages are added.

const app = createApp(App);
app.use(createPinia());
app.use(router);
app.mount("#app");
