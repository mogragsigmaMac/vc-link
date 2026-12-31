<script setup lang="ts">
defineProps<{ title: string; description?: string }>();
</script>

<template>
  <div class="empty-state">
    <p class="title">
      {{ title }}
    </p>
    <p
      v-if="description"
      class="muted"
    >
      {{ description }}
    </p>
    <div
      v-if="$slots.default"
      class="action"
    >
      <slot />
    </div>
  </div>
</template>

<style scoped>
.empty-state {
  display: grid;
  justify-items: center;
  gap: var(--space-1);
  padding: var(--space-8) var(--space-4);
  color: var(--color-text);
  text-align: center;
}

.title {
  font-weight: 600;
}

.muted {
  max-width: 48ch;
}

.action {
  margin-top: var(--space-3);
}
</style>
