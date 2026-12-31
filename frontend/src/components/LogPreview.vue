<script setup lang="ts">
import { computed } from "vue";
import { readEvidenceText } from "../api/qa";
import type { Evidence } from "../api/types";
import { useLoader } from "../composables/useLoader";
import { describeError } from "../lib/errors";

const MAX_CHARACTERS = 20_000;
const props = defineProps<{ project: string; evidence: Evidence }>();
const text = useLoader(
  () => readEvidenceText(props.project, props.evidence.code),
  [() => props.evidence.code],
);
const shown = computed(() => {
  if (text.error.value) return describeError(text.error.value).message;
  if (text.data.value === null) return "正在读取…";
  return text.data.value.length > MAX_CHARACTERS
    ? `${text.data.value.slice(0, MAX_CHARACTERS)}\n… 内容较长，下载后查看全文`
    : text.data.value;
});
</script>

<template>
  <pre
    class="log-preview"
    tabindex="0"
    :aria-label="`${evidence.code} 内容`"
  >{{ shown }}</pre>
</template>

<style scoped>
.log-preview {
  max-height: 220px;
  margin: 0;
  padding: var(--space-3);
  overflow: auto;
  border-radius: var(--radius);
  background: var(--color-console);
  color: var(--color-console-text);
  font-family: var(--font-mono);
  font-size: var(--font-xs);
  line-height: 1.6;
  overflow-wrap: anywhere;
  white-space: pre-wrap;
}
</style>
