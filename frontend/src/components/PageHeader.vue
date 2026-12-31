<script setup lang="ts">
defineProps<{ title: string; description: string }>();
</script>

<template>
  <header class="page-header">
    <div>
      <h1>{{ title }}</h1>
      <p class="muted">
        {{ description }}
      </p>
    </div>
    <div class="actions">
      <slot name="actions" />
    </div>
  </header>
</template>

<style scoped>
.page-header {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-3) var(--space-6);
  margin-bottom: var(--space-5);
}

h1 {
  font-size: var(--font-xl);
  font-weight: 600;
  line-height: 1.4;
}

p {
  max-width: 72ch;
}

.actions {
  display: flex;
  gap: var(--space-2);
}
</style>
