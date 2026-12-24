import "./style.css";
// ElMessage / ElMessageBox are plain function calls that every page imports by
// hand. The auto-import plugins (vite.config.ts) only add a component's CSS
// when *they* inject the import, which they skip once a file imports the name
// itself -- so without these two lines the toasts and confirm boxes rendered
// unstyled (position: static) at the very bottom of the page, out of sight.
import "element-plus/es/components/message/style/css";
import "element-plus/es/components/message-box/style/css";

import { createPinia } from "pinia";
import { createApp } from "vue";

import { onSessionChange } from "./api/client";
import App from "./App.vue";
import { unsavedChanges } from "./composables/useUnsavedGuard";
import router from "./router";
import { useAuthStore } from "./stores/auth";

// Element Plus components and their CSS are registered per-component by the
// unplugin-auto-import / unplugin-vue-components plugins (vite.config.ts),
// not with a global app.use(ElementPlus) -- keeps the production bundle
// scoped to what each page actually uses as more pages are added.

const app = createApp(App);
app.use(createPinia());
app.use(router);

const auth = useAuthStore();
onSessionChange({
  refreshed: (user) => auth.setUser(user),
  expired: () => {
    // On first load nobody is logged in yet: the router guard handles that.
    if (!auth.user) return;
    // Never throw typed work away. The page that was saving shows how to log
    // in from a second tab and go on (components/SaveProblem.vue).
    if (unsavedChanges() !== "") return;
    auth.setUser(null);
    void router.replace({ name: "login", query: { redirect: router.currentRoute.value.fullPath, expired: "1" } });
  },
});

app.mount("#app");
