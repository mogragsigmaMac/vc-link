<script setup lang="ts">
import { DeleteOutlined } from "@ant-design/icons-vue";
import { Button, Select } from "ant-design-vue";
import { computed, ref } from "vue";
import { listUnattachedEvidence, uploadEvidence } from "../api/qa";
import type { Evidence } from "../api/types";
import { useAction } from "../composables/useAction";
import { useLoader } from "../composables/useLoader";
import { formatSize } from "../lib/format";
import FileButton from "./FileButton.vue";
import { vLabel } from "../lib/vLabel";

/** Upload files, or take ones uploaded earlier (for example from the CLI) and not used yet. */
const props = defineProps<{
  project: string;
  label: string;
  /** Codes chosen elsewhere in the same form. One file can only prove one thing. */
  taken?: string[];
}>();
const codes = defineModel<string[]>({ required: true });
const { busy, run } = useAction();
const known = ref(new Map<string, Evidence>());
const earlier = useLoader(() => listUnattachedEvidence(props.project), [() => props.project]);

const options = computed(() =>
  (earlier.data.value ?? [])
    .filter((item) => !codes.value.includes(item.code) && !props.taken?.includes(item.code))
    .map((item) => ({ value: item.code, label: `${item.code} · ${item.filename}` })),
);

const upload = (files: File[]) =>
  run(async () => {
    for (const file of files) {
      const evidence = await uploadEvidence(props.project, file);
      known.value.set(evidence.code, evidence);
      codes.value = [...codes.value, evidence.code];
    }
  });

function takeEarlier(code: unknown): void {
  const item = earlier.data.value?.find((candidate) => candidate.code === code);
  if (item === undefined) return;
  known.value.set(item.code, item);
  codes.value = [...codes.value, item.code];
}

const remove = (code: string): void => {
  codes.value = codes.value.filter((item) => item !== code);
  void earlier.reload();
};
const describe = (code: string): string => {
  const item = known.value.get(code);
  return item === undefined ? "" : `${item.filename} · ${formatSize(item.size)}`;
};
</script>

<template>
  <div class="evidence-picker">
    <div class="sources">
      <FileButton
        :label="label"
        multiple
        :loading="busy"
        @files="upload"
      />
      <Select
        v-if="options.length > 0"
        v-label="`${label}：选用已上传的证据`"
        :value="undefined"
        size="small"
        class="earlier"
        :options="options"
        placeholder="选用已上传、未使用的证据"
        @select="takeEarlier"
      />
    </div>
    <ul v-if="codes.length > 0">
      <li
        v-for="code in codes"
        :key="code"
      >
        <span class="tabular">{{ code }}</span>
        <span class="muted">{{ describe(code) }}</span>
        <Button
          type="text"
          size="small"
          :aria-label="`移除 ${code}`"
          @click="remove(code)"
        >
          <template #icon>
            <DeleteOutlined aria-hidden="true" />
          </template>
        </Button>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.sources {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.earlier {
  width: 240px;
}

ul {
  margin-top: var(--space-2);
}

li {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

li .muted {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
