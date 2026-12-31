<script setup lang="ts">
import type { Tone } from "../lib/labels";

withDefaults(defineProps<{ tone?: Tone; label: string }>(), { tone: "neutral" });
</script>

<template>
  <span
    class="status-tag"
    :class="tone"
  >{{ label }}</span>
</template>

<style scoped>
.status-tag {
  display: inline-block;
  padding: 0 var(--space-2);
  border: 1px solid var(--color-border);
  border-radius: var(--space-1);
  background: var(--color-surface-muted);
  color: var(--color-text-secondary);
  font-size: var(--font-xs);
  line-height: 20px;
  white-space: nowrap;
}

.info {
  border-color: var(--color-primary-border);
  background: var(--color-primary-soft);
  color: var(--color-primary-hover);
}

.success {
  border-color: var(--color-success-border);
  background: var(--color-success-soft);
  color: var(--color-success);
}

.warning {
  border-color: var(--color-warning-border);
  background: var(--color-warning-soft);
  color: var(--color-warning);
}

.danger {
  border-color: var(--color-danger-border);
  background: var(--color-danger-soft);
  color: var(--color-danger-text);
}
</style>
