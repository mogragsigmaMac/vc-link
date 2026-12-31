<script setup lang="ts">
import { Alert } from "ant-design-vue";
import { RouterLink } from "vue-router";
import type { UnmetCondition } from "../api/types";
import { describeUnmet } from "../lib/gate";
import { codeRoute } from "../lib/routes";

defineProps<{ project: string; unmet: readonly UnmetCondition[] }>();
</script>

<template>
  <Alert
    type="error"
    show-icon
    role="alert"
    :message="`还有 ${unmet.length} 项没有完成，不能标记为已修复`"
  >
    <template #description>
      <ul class="unmet">
        <li
          v-for="item in unmet"
          :key="`${item.condition}:${item.code}`"
        >
          <span><strong>{{ describeUnmet(item).title }}</strong> {{ describeUnmet(item).next }}</span>
          <RouterLink
            v-if="codeRoute(project, item.code) !== null"
            :to="codeRoute(project, item.code) ?? ''"
            :aria-label="`打开 ${item.code}`"
          >
            打开 {{ item.code }}
          </RouterLink>
        </li>
      </ul>
    </template>
  </Alert>
</template>

<style scoped>
.unmet li {
  display: flex;
  justify-content: space-between;
  gap: var(--space-4);
  padding: var(--space-1) 0;
}

.unmet a {
  flex: none;
  white-space: nowrap;
}
</style>
