<script setup lang="ts">
import { useId } from "vue";

defineProps<{
  label: string;
  required?: boolean;
  hint?: string;
  error?: string | null;
  /** The field holds several controls, so the label names the group instead of one input. */
  group?: boolean;
}>();
const id = useId();
</script>

<template>
  <div
    class="form-field"
    :role="group ? 'group' : undefined"
    :aria-labelledby="group ? `${id}-label` : undefined"
  >
    <component
      :is="group ? 'span' : 'label'"
      :id="`${id}-label`"
      class="label"
      :for="group ? undefined : id"
    >
      {{ label }}<span
        v-if="required"
        aria-hidden="true"
        class="required"
      > *</span>
    </component>
    <slot :id="id" />
    <p
      v-if="error"
      class="error"
      role="alert"
    >
      {{ error }}
    </p>
    <p
      v-else-if="hint"
      class="hint"
    >
      {{ hint }}
    </p>
  </div>
</template>

<style scoped>
.form-field {
  display: grid;
  gap: var(--space-1);
  min-width: 0;
}

.label {
  font-weight: 600;
  font-size: var(--font-sm);
}

.required,
.error {
  color: var(--color-danger-text);
}

.hint,
.error {
  font-size: var(--font-xs);
}

.hint {
  color: var(--color-text-secondary);
}
</style>
