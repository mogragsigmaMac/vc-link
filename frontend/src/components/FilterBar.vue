<script setup lang="ts" generic="V extends string">
import { Input } from "ant-design-vue";
import { SearchOutlined } from "@ant-design/icons-vue";

defineProps<{
  options: { value: V | "all"; label: string; count: number }[];
  searchLabel?: string;
}>();
const selected = defineModel<V | "all">("selected", { required: true });
const keyword = defineModel<string>("keyword", { default: "" });
</script>

<template>
  <div class="filter-bar">
    <div
      class="segments"
      role="group"
      aria-label="按状态筛选"
    >
      <button
        v-for="option in options"
        :key="option.value"
        type="button"
        :aria-pressed="selected === option.value"
        @click="selected = option.value"
      >
        {{ option.label }}
        <span class="tabular">{{ option.count }}</span>
      </button>
    </div>
    <slot />
    <Input
      v-if="searchLabel"
      v-model:value="keyword"
      class="keyword"
      :placeholder="searchLabel"
      :aria-label="searchLabel"
      allow-clear
    >
      <template #prefix>
        <SearchOutlined
          class="muted"
          aria-hidden="true"
        />
      </template>
    </Input>
  </div>
</template>

<style scoped>
.filter-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-3);
  margin-bottom: var(--space-3);
}

.segments {
  display: flex;
  max-width: 100%;
  padding: 2px;
  overflow-x: auto;
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  background: var(--color-surface);
}

button {
  padding: 2px var(--space-3);
  border: 0;
  border-radius: var(--space-1);
  background: none;
  color: var(--color-text-secondary);
  font: inherit;
  line-height: 24px;
  white-space: nowrap;
  cursor: pointer;
  transition:
    background-color 150ms ease-out,
    color 150ms ease-out;
}

button:hover {
  color: var(--color-text);
}

button:focus-visible {
  outline-offset: -2px;
}

button[aria-pressed="true"] {
  background: var(--color-primary-soft);
  color: var(--color-primary-hover);
  font-weight: 600;
}

button span {
  margin-left: var(--space-1);
  font-size: var(--font-xs);
  font-weight: 400;
}

.keyword {
  width: 220px;
  margin-left: auto;
}

@media (max-width: 640px) {
  .keyword {
    width: 100%;
  }
}
</style>
