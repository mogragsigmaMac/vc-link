import { createApp } from "vue";
import "ant-design-vue/dist/reset.css";
import "./styles/base.css";
import App from "./App.vue";
import { router } from "./router";
import { watchSessionEnd } from "./state/session";
import { applyCssVariables } from "./theme/tokens";

applyCssVariables();
watchSessionEnd(() => {
  const { name, fullPath } = router.currentRoute.value;
  if (name !== "login") void router.replace({ name: "login", query: { next: fullPath } });
});
createApp(App).use(router).mount("#app");
