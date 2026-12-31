<script setup lang="ts">
import { ConfigProvider } from "ant-design-vue";
import zhCN from "ant-design-vue/es/locale/zh_CN";
import { RouterView, useRoute } from "vue-router";
import AppShell from "./components/AppShell.vue";
import { session } from "./state/session";
import { antdTheme } from "./theme/tokens";

const route = useRoute();
</script>

<template>
  <ConfigProvider
    :theme="antdTheme"
    :locale="zhCN"
    :auto-insert-space-in-button="false"
  >
    <AppShell v-if="route.meta.signedIn && session.principal !== null">
      <RouterView v-slot="{ Component }">
        <component
          :is="Component"
          :key="`${String(route.name)}:${String(route.params.project ?? '')}`"
        />
      </RouterView>
    </AppShell>
    <RouterView v-else-if="!route.meta.signedIn" />
  </ConfigProvider>
</template>
