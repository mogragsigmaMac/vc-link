<script setup lang="ts">
import { onMounted, ref } from "vue";
import { fetchHealth, type HealthResponse } from "./api/client";

const health = ref<HealthResponse | null>(null);
const error = ref<string | null>(null);

onMounted(async () => {
  try {
    health.value = await fetchHealth();
  } catch (err) {
    error.value = err instanceof Error ? err.message : "health check failed";
  }
});
</script>

<template>
  <div class="shell">
    <aside class="nav">
      <div class="brand">
        VC Link
      </div>
      <a-menu
        mode="inline"
        :selected-keys="['home']"
      >
        <a-menu-item key="home">
          工作台
        </a-menu-item>
      </a-menu>
    </aside>
    <div class="main">
      <header class="header">
        <div class="title">
          Phase 0 骨架
        </div>
        <div class="subtitle">
          身份、Key 鉴权与三端入口已接通。业务 CRUD 在后续阶段交付。
        </div>
      </header>
      <main class="content">
        <a-card
          title="服务健康"
          :bordered="true"
        >
          <a-alert
            v-if="health"
            type="success"
            show-icon
            :message="`app ${health.app} · database ${health.database}`"
          />
          <a-alert
            v-else-if="error"
            type="warning"
            show-icon
            :message="error"
          />
          <a-skeleton
            v-else
            active
            :paragraph="{ rows: 1 }"
          />
        </a-card>
      </main>
    </div>
  </div>
</template>

<style scoped>
.shell {
  display: flex;
  min-height: 100vh;
  background: var(--color-bg);
}

.nav {
  width: 220px;
  flex: 0 0 220px;
  background: var(--color-surface);
  border-right: 1px solid var(--color-border);
}

.brand {
  padding: var(--space-4) var(--space-4) var(--space-3);
  font-weight: 650;
  letter-spacing: 0.02em;
}

.main {
  flex: 1;
  min-width: 0;
}

.header {
  padding: var(--space-4) var(--space-6);
  background: var(--color-surface);
  border-bottom: 1px solid var(--color-border);
}

.title {
  font-size: 16px;
  font-weight: 650;
}

.subtitle {
  color: var(--color-text-secondary);
  margin-top: var(--space-1);
}

.content {
  padding: var(--space-6);
}

@media (max-width: 768px) {
  .shell {
    flex-direction: column;
  }

  .nav {
    width: 100%;
    flex-basis: auto;
    border-right: 0;
    border-bottom: 1px solid var(--color-border);
  }

  .header,
  .content {
    padding: var(--space-4);
  }
}
</style>
