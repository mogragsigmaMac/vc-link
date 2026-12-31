<script setup lang="ts">
import { Button } from "ant-design-vue";
import { computed, ref } from "vue";
import type { RoutedCategory } from "../../api/types";
import FormField from "../../components/FormField.vue";
import RefSelect from "../../components/RefSelect.vue";
import { ROUTES, TARGET_KINDS, TARGET_LABEL } from "./routing";

defineProps<{ project: string; busy: boolean; cancellable: boolean }>();
const emit = defineEmits<{
  submit: [category: RoutedCategory, targets: string[]];
  cancel: [];
}>();
const category = ref<RoutedCategory | null>(null);
const targets = ref<string[]>([]);
const attempted = ref(false);
const targetError = computed(() =>
  attempted.value && category.value !== null && targets.value.length === 0
    ? `请选择${TARGET_LABEL[category.value]}。`
    : null,
);

function choose(next: RoutedCategory): void {
  if (next !== category.value) targets.value = [];
  category.value = next;
}

function submit(): void {
  attempted.value = true;
  if (category.value !== null && targets.value.length > 0) {
    emit("submit", category.value, targets.value);
  }
}
</script>

<template>
  <form
    class="route-form"
    @submit.prevent="submit"
  >
    <div
      class="choices"
      role="group"
      aria-label="问题类别"
    >
      <button
        v-for="option in ROUTES"
        :key="option.category"
        type="button"
        :aria-pressed="category === option.category"
        @click="choose(option.category)"
      >
        <strong>{{ option.title }}</strong>
        <span>{{ option.effect }}</span>
      </button>
    </div>
    <FormField
      v-if="category !== null"
      v-slot="{ id }"
      :label="TARGET_LABEL[category]"
      required
      :error="targetError"
    >
      <RefSelect
        :id="id"
        v-model="targets"
        :project="project"
        :kinds="TARGET_KINDS[category]"
        multiple
      />
    </FormField>
    <div
      v-if="category !== null || cancellable"
      class="form-actions"
    >
      <Button
        v-if="category !== null"
        type="primary"
        html-type="submit"
        :loading="busy"
      >
        确认分流
      </Button>
      <Button
        v-if="cancellable"
        @click="emit('cancel')"
      >
        取消
      </Button>
    </div>
  </form>
</template>

<style scoped>
.route-form {
  display: grid;
  gap: var(--space-4);
}

.choices {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
  gap: var(--space-3);
}

button[aria-pressed] {
  display: grid;
  gap: var(--space-1);
  padding: var(--space-3) var(--space-4);
  border: 1px solid var(--color-border-strong);
  border-radius: var(--radius);
  background: var(--color-surface);
  color: var(--color-text);
  font: inherit;
  text-align: left;
  cursor: pointer;
  transition:
    border-color 150ms ease-out,
    background-color 150ms ease-out;
}

button[aria-pressed] span {
  color: var(--color-text-secondary);
  font-size: var(--font-sm);
}

button[aria-pressed]:hover {
  border-color: var(--color-primary);
}

button[aria-pressed="true"] {
  border-color: var(--color-primary);
  background: var(--color-primary-soft);
}
</style>
