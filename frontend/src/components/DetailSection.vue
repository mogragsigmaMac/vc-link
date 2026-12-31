<script setup lang="ts">
import { useId } from "vue";

defineProps<{ title: string }>();
const id = useId();
</script>

<template>
  <section :aria-labelledby="id">
    <div class="head">
      <h3
        :id="id"
        class="section-title"
      >
        {{ title }}
      </h3>
      <slot name="action" />
    </div>
    <slot />
  </section>
</template>

<style scoped>
.head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  min-height: 24px;
  margin-bottom: var(--space-2);
}
</style>
