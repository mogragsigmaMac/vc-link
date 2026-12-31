<script setup lang="ts">
import { RouterLink, type RouteLocationRaw } from "vue-router";

export interface Fact {
  label: string;
  value: string;
  mono?: boolean;
  to?: RouteLocationRaw;
}

defineProps<{ facts: Fact[] }>();
const isWebAddress = (value: string): boolean => /^https?:\/\//.test(value);
</script>

<template>
  <dl class="fact-list">
    <div
      v-for="fact in facts"
      :key="fact.label"
    >
      <dt class="muted">
        {{ fact.label }}
      </dt>
      <dd :class="{ mono: fact.mono }">
        <RouterLink
          v-if="fact.to"
          :to="fact.to"
        >
          {{ fact.value }}
        </RouterLink>
        <a
          v-else-if="isWebAddress(fact.value)"
          :href="fact.value"
          target="_blank"
          rel="noopener noreferrer"
        >{{ fact.value }}</a>
        <template v-else>
          {{ fact.value }}
        </template>
      </dd>
    </div>
  </dl>
</template>

<style scoped>
.fact-list {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
  gap: var(--space-3) var(--space-5);
}

dt {
  font-size: var(--font-xs);
}

dd {
  overflow-wrap: anywhere;
  font-variant-numeric: tabular-nums;
}
</style>
