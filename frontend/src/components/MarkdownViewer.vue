<script setup lang="ts">
import { computed } from "vue";
import { renderMarkdown } from "../lib/markdown";

const props = defineProps<{ source: string; empty?: string }>();
const html = computed(() => renderMarkdown(props.source));
</script>

<template>
  <p
    v-if="source.trim() === ''"
    class="muted"
  >
    {{ empty ?? "没有内容。" }}
  </p>
  <!-- renderMarkdown escapes raw HTML, so this only contains markup it produced. -->
  <!-- eslint-disable vue/no-v-html -->
  <div
    v-else
    class="markdown"
    v-html="html"
  />
  <!-- eslint-enable vue/no-v-html -->
</template>

<style scoped>
.markdown {
  max-width: 75ch;
  overflow-wrap: anywhere;
}

.markdown :deep(> * + *) {
  margin-top: var(--space-3);
}

.markdown :deep(:is(h1, h2, h3, h4)) {
  margin-top: var(--space-5);
  font-size: var(--font);
  font-weight: 600;
}

.markdown :deep(h1) {
  font-size: var(--font-lg);
}

.markdown :deep(> :first-child) {
  margin-top: 0;
}

.markdown :deep(ul),
.markdown :deep(ol) {
  padding-left: var(--space-5);
}

.markdown :deep(ul) {
  list-style: disc;
}

.markdown :deep(ol) {
  list-style: decimal;
}

.markdown :deep(code) {
  padding: 1px var(--space-1);
  border-radius: var(--space-1);
  background: var(--color-canvas);
  font-family: var(--font-mono);
  font-size: var(--font-sm);
}

.markdown :deep(pre) {
  padding: var(--space-3);
  overflow-x: auto;
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  background: var(--color-canvas);
}

.markdown :deep(pre code) {
  padding: 0;
}

.markdown :deep(blockquote) {
  margin-inline: 0;
  padding-left: var(--space-4);
  color: var(--color-text-secondary);
}

.markdown :deep(table) {
  display: block;
  overflow-x: auto;
  border-collapse: collapse;
}

.markdown :deep(:is(th, td)) {
  padding: var(--space-1) var(--space-3);
  border: 1px solid var(--color-border);
  text-align: left;
}

.markdown :deep(img) {
  max-width: 100%;
}
</style>
