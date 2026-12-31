<script setup lang="ts">
defineProps<{ facts: { label: string; value: string; mono?: boolean }[] }>();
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
        {{ fact.value }}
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
