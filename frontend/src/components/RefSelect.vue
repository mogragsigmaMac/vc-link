<script setup lang="ts">
import { Select } from "ant-design-vue";
import { computed } from "vue";
import { listArtifacts } from "../api/artifacts";
import type { ArtifactKind, ArtifactRow } from "../api/types";
import { useLoader } from "../composables/useLoader";
import { describeError } from "../lib/errors";
import { KIND, statusOf } from "../lib/labels";
import { vLabel } from "../lib/vLabel";

/** Pick artifacts of the given kinds by code or title. The value is a list of codes. */
const props = defineProps<{
  id?: string;
  project: string;
  kinds: ArtifactKind[];
  multiple?: boolean;
  exclude?: string[];
  placeholder?: string;
  label?: string;
}>();
const emit = defineEmits<{ pick: [rows: ArtifactRow[]] }>();
const codes = defineModel<string[]>({ required: true });

const rows = useLoader(
  async () =>
    (await Promise.all(props.kinds.map((kind) => listArtifacts(props.project, kind)))).flat(),
  [() => props.project, () => props.kinds.join()],
);
const groups = computed(() =>
  props.kinds.map((kind) => ({
    label: KIND[kind],
    options: (rows.data.value ?? [])
      .filter((row) => row.kind === kind && !props.exclude?.includes(row.code))
      .map((row) => ({
        value: row.code,
        label: `${row.code} · ${row.title}`,
        status: statusOf(row.status).label,
      })),
  })),
);
const value = computed(() => (props.multiple ? codes.value : codes.value[0]));

function change(next: unknown): void {
  const picked = Array.isArray(next) ? next.map(String) : next === undefined ? [] : [String(next)];
  codes.value = picked;
  emit("pick", (rows.data.value ?? []).filter((row) => picked.includes(row.code)));
}
</script>

<template>
  <Select
    :id="id"
    v-label="label"
    :value="value"
    :mode="multiple ? 'multiple' : undefined"
    :options="groups"
    :loading="rows.loading.value"
    :placeholder="placeholder ?? '按编号或名称选择'"
    :not-found-content="rows.error.value ? describeError(rows.error.value).message : '没有可选条目'"
    show-search
    allow-clear
    option-filter-prop="label"
    style="width: 100%"
    @change="change"
  />
</template>
