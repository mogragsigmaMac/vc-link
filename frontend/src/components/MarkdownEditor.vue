<script setup lang="ts">
import { Textarea } from "ant-design-vue";
import { ref } from "vue";
import MarkdownViewer from "./MarkdownViewer.vue";

withDefaults(defineProps<{ id: string; rows?: number; placeholder?: string }>(), {
  rows: 8,
  placeholder: "支持 Markdown",
});
const text = defineModel<string>({ required: true });
const previewing = ref(false);
</script>

<template>
  <div class="markdown-editor">
    <div class="modes">
      <button
        type="button"
        :aria-pressed="!previewing"
        @click="previewing = false"
      >
        编辑
      </button>
      <button
        type="button"
        :aria-pressed="previewing"
        @click="previewing = true"
      >
        预览
      </button>
    </div>
    <div
      v-if="previewing"
      class="preview"
    >
      <MarkdownViewer
        :source="text"
        empty="没有可预览的内容。"
      />
    </div>
    <Textarea
      v-else
      :id="id"
      v-model:value="text"
      class="mono"
      :bordered="false"
      :placeholder="placeholder"
      :auto-size="{ minRows: rows, maxRows: 24 }"
    />
  </div>
</template>

<style scoped>
.markdown-editor {
  border: 1px solid var(--color-border-strong);
  border-radius: var(--radius);
  transition: border-color 150ms ease-out;
}

.markdown-editor:focus-within {
  border-color: var(--color-primary);
}

.modes {
  display: flex;
  gap: var(--space-3);
  padding: var(--space-1) var(--space-3);
  border-bottom: 1px solid var(--color-border);
}

.modes button {
  padding: 0;
  border: 0;
  background: none;
  color: var(--color-text-secondary);
  font: inherit;
  font-size: var(--font-sm);
  cursor: pointer;
}

.modes button[aria-pressed="true"] {
  color: var(--color-primary);
  font-weight: 600;
}

.preview {
  min-height: 120px;
  padding: var(--space-3);
}
</style>
