<script setup lang="ts">
import { Modal, Select, Skeleton } from "ant-design-vue";
import { computed, ref, watch } from "vue";
import { getRevisionDiff, listRevisions } from "../api/artifacts";
import type { ArtifactKind, Revision } from "../api/types";
import { useLoader } from "../composables/useLoader";
import { parseUnifiedDiff } from "../lib/diff";
import { formatTime } from "../lib/format";
import EmptyState from "./EmptyState.vue";
import ErrorNotice from "./ErrorNotice.vue";
import { vLabel } from "../lib/vLabel";

/** Mount it to open it. Without a range it compares the two newest versions. */
const props = defineProps<{
  project: string;
  kind: ArtifactKind;
  code: string;
  range?: { from: number; to: number };
}>();
const emit = defineEmits<{ close: [] }>();

const revisions = useLoader(async () => {
  const found = await listRevisions(props.project, props.code, props.kind);
  return found.sort((a, b) => b.version - a.version);
});
const from = ref(props.range?.from ?? 0);
const to = ref(props.range?.to ?? 0);
watch(revisions.data, (found) => {
  if (found === null || props.range !== undefined) return;
  to.value = found[0]?.version ?? 0;
  from.value = found[1]?.version ?? 0;
});

const diff = useLoader(
  async () =>
    from.value === 0 || from.value === to.value
      ? null
      : getRevisionDiff(props.project, props.code, props.kind, from.value, to.value),
  [from, to],
);
const lines = computed(() => parseUnifiedDiff(diff.data.value?.diff ?? ""));
const options = computed(() =>
  (revisions.data.value ?? []).map((revision) => ({
    value: revision.version,
    label: `v${revision.version} · ${formatTime(revision.created_at)} · ${revision.author}`,
  })),
);
/** Notes of every version after the older one, so no step of the change goes unexplained. */
const notes = computed<Revision[]>(() => {
  const [low, high] = from.value < to.value ? [from.value, to.value] : [to.value, from.value];
  return (revisions.data.value ?? []).filter(
    (revision) => revision.version > low && revision.version <= high,
  );
});
</script>

<template>
  <Modal
    open
    :title="`${code} 版本差异`"
    :footer="null"
    :width="920"
    centered
    @cancel="emit('close')"
  >
    <ErrorNotice
      v-if="revisions.error.value"
      :error="revisions.error.value"
      :retry="revisions.reload"
    />
    <Skeleton
      v-else-if="revisions.data.value === null"
      active
    />
    <EmptyState
      v-else-if="revisions.data.value.length < 2"
      title="只有一个版本"
      description="修改并保存后，可以在这里逐行对比改动。"
    />
    <div
      v-else
      class="revision-diff"
    >
      <div class="versions">
        <Select
          v-model:value="from"
          v-label="'旧版本'"
          :options="options"
        />
        <span class="muted">对比</span>
        <Select
          v-model:value="to"
          v-label="'新版本'"
          :options="options"
        />
      </div>
      <ul
        v-if="notes.length > 0"
        class="notes"
        aria-label="修改说明"
      >
        <li
          v-for="note in notes"
          :key="note.version"
        >
          <span class="tabular muted">v{{ note.version }}</span>
          <span>{{ note.change_note || "没有填写修改说明" }}</span>
          <span class="muted">{{ note.author }}</span>
        </li>
      </ul>
      <p v-if="diff.data.value && diff.data.value.from_title !== diff.data.value.to_title">
        标题：<del>{{ diff.data.value.from_title }}</del> → <ins>{{ diff.data.value.to_title }}</ins>
      </p>
      <ErrorNotice
        v-if="diff.error.value"
        :error="diff.error.value"
        :retry="diff.reload"
      />
      <Skeleton
        v-else-if="diff.loading.value"
        active
      />
      <EmptyState
        v-else-if="lines.length === 0"
        title="正文没有变化"
        description="这两个版本之间只改动了标题、状态或其他字段。"
      />
      <div
        v-else
        class="lines"
        role="region"
        aria-label="逐行差异"
        tabindex="0"
      >
        <table>
          <tbody>
            <tr
              v-for="(line, index) in lines"
              :key="index"
              :class="line.type"
            >
              <td class="number">
                {{ line.oldNumber ?? "" }}
              </td>
              <td class="number">
                {{ line.newNumber ?? "" }}
              </td>
              <td class="sign">
                {{ line.type === "added" ? "+" : line.type === "removed" ? "-" : "" }}
              </td>
              <td class="text">
                {{ line.text }}
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </Modal>
</template>

<style scoped>
.revision-diff {
  display: grid;
  gap: var(--space-4);
}

.versions {
  display: grid;
  grid-template-columns: 1fr auto 1fr;
  align-items: center;
  gap: var(--space-3);
}

.versions > * {
  min-width: 0;
}

.notes {
  max-height: 120px;
  overflow-y: auto;
}

.notes li {
  display: flex;
  gap: var(--space-3);
}

ins {
  text-decoration: none;
}

.lines {
  max-height: 56vh;
  overflow: auto;
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
}

table {
  width: 100%;
  border-collapse: collapse;
  font-family: var(--font-mono);
  font-size: var(--font-sm);
  line-height: 22px;
}

.number,
.sign {
  width: 1%;
  padding: 0 var(--space-2);
  color: var(--color-text-secondary);
  text-align: right;
  user-select: none;
  vertical-align: top;
}

.text {
  padding-right: var(--space-3);
  overflow-wrap: anywhere;
  white-space: pre-wrap;
}

.added {
  background: var(--color-success-soft);
}

.removed {
  background: var(--color-danger-soft);
}

.added .sign {
  color: var(--color-success);
}

.removed .sign {
  color: var(--color-danger-text);
}

.hunk {
  background: var(--color-canvas);
  color: var(--color-text-secondary);
}

@media (max-width: 640px) {
  .versions {
    grid-template-columns: 1fr;
  }
}
</style>
