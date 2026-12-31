<script setup lang="ts">
import { DisconnectOutlined, PlusOutlined } from "@ant-design/icons-vue";
import { Button, Popconfirm, Select } from "ant-design-vue";
import { computed, ref } from "vue";
import { RouterLink } from "vue-router";
import { linkTrace, unlinkTrace } from "../api/artifacts";
import type { ArtifactRow, ChainNode, Lineage, LineageLink, TraceRel } from "../api/types";
import { useAction } from "../composables/useAction";
import { KIND, REL, statusOf } from "../lib/labels";
import { ARTIFACT_KINDS, codeRoute, isArtifactKind } from "../lib/routes";
import { ARTIFACT_RELS, defaultRel, isUpstream } from "../lib/trace";
import DetailSection from "./DetailSection.vue";
import RefSelect from "./RefSelect.vue";
import { vLabel } from "../lib/vLabel";

const props = defineProps<{ project: string; lineage: Lineage; editable: boolean }>();
const emit = defineEmits<{ changed: [] }>();
const { busy, run } = useAction();

/** The chain in order, with items of the same kind side by side. */
const stages = computed(() => {
  const { upstream, current, downstream } = props.lineage;
  const grouped: { key: string; nodes: ChainNode[] }[] = [];
  for (const node of [...upstream, current, ...downstream]) {
    const last = grouped.at(-1);
    const sameStage = last?.nodes[0]?.kind === node.kind;
    if (last !== undefined && sameStage) last.nodes.push(node);
    else grouped.push({ key: node.code, nodes: [node] });
  }
  return grouped;
});

const describe = (node: ChainNode): string => {
  const parts = [`${KIND[node.kind]} ${node.code} ${node.title}`];
  if (node.status !== null) parts.push(statusOf(node.status).label);
  if (node.open_impact_flags.length > 0) {
    parts.push(`未确认影响：${node.open_impact_flags.join("、")}`);
  }
  return parts.join(" · ");
};

const otherEnd = (link: LineageLink): ChainNode =>
  link.from.code === props.lineage.current.code ? link.to : link.from;

const adding = ref(false);
const picked = ref<string[]>([]);
const rel = ref<TraceRel>("derives");
const pickedRow = ref<ArtifactRow | null>(null);
const relOptions = ARTIFACT_RELS.map((value) => ({ value, label: `${REL[value]} ${value}` }));

function pick(rows: ArtifactRow[]): void {
  pickedRow.value = rows[0] ?? null;
  const { kind } = props.lineage.current;
  if (pickedRow.value !== null && isArtifactKind(pickedRow.value.kind) && isArtifactKind(kind)) {
    rel.value = defaultRel(kind, pickedRow.value.kind);
  }
}

async function add(): Promise<void> {
  const other = pickedRow.value;
  const { current } = props.lineage;
  if (other === null || !isArtifactKind(other.kind) || !isArtifactKind(current.kind)) return;
  const currentFirst = isUpstream(current.kind, other.kind);
  const [from, to] = currentFirst ? [current.code, other.code] : [other.code, current.code];
  const done = await run(async () => {
    await linkTrace(props.project, from, to, rel.value);
  });
  if (!done) return;
  adding.value = false;
  picked.value = [];
  pickedRow.value = null;
  emit("changed");
}

const remove = (link: LineageLink) =>
  run(async () => {
    await unlinkTrace(props.project, link.from.code, link.to.code, link.rel);
    emit("changed");
  });
</script>

<template>
  <DetailSection title="溯源链">
    <template #action>
      <Button
        v-if="editable && !adding"
        type="link"
        size="small"
        @click="adding = true"
      >
        <template #icon>
          <PlusOutlined aria-hidden="true" />
        </template>
        添加关系
      </Button>
    </template>
    <ol class="chain">
      <li
        v-for="stage in stages"
        :key="stage.key"
      >
        <template
          v-for="node in stage.nodes"
          :key="node.code"
        >
          <span
            v-if="node.code === lineage.current.code"
            class="node current"
            :class="{ flagged: node.open_impact_flags.length > 0 }"
            aria-current="true"
            :title="describe(node)"
          >{{ node.code }}</span>
          <RouterLink
            v-else
            class="node"
            :class="{ flagged: node.open_impact_flags.length > 0 }"
            :to="codeRoute(project, node.code) ?? ''"
            :title="describe(node)"
          >
            {{ node.code }}<span
              v-if="node.open_impact_flags.length > 0"
              class="visually-hidden"
            >，有未确认的影响标记</span>
          </RouterLink>
        </template>
      </li>
    </ol>
    <p
      v-if="stages.length === 1 && lineage.links.length === 0"
      class="muted hint"
    >
      还没有上下游关系。{{ editable ? "添加关系后，变更会自动标记受影响的下游条目。" : "" }}
    </p>
    <form
      v-if="adding"
      class="add"
      @submit.prevent="add"
    >
      <RefSelect
        v-model="picked"
        :project="project"
        :kinds="ARTIFACT_KINDS"
        :exclude="[lineage.current.code]"
        label="要关联的条目"
        placeholder="选择要关联的条目"
        @pick="pick"
      />
      <Select
        v-model:value="rel"
        v-label="'关系类型'"
        :options="relOptions"
      />
      <div class="form-actions">
        <Button
          type="primary"
          html-type="submit"
          :disabled="pickedRow === null"
          :loading="busy"
        >
          关联
        </Button>
        <Button @click="adding = false">
          取消
        </Button>
      </div>
    </form>
    <ul
      v-if="lineage.links.length > 0"
      class="links"
      aria-label="直接关系"
    >
      <li
        v-for="link in lineage.links"
        :key="link.id"
      >
        <span class="muted rel">{{ REL[link.rel] }}</span>
        <RouterLink
          class="tabular"
          :to="codeRoute(project, otherEnd(link).code) ?? ''"
        >
          {{ otherEnd(link).code }}
        </RouterLink>
        <span class="title">{{ otherEnd(link).title === otherEnd(link).code ? "" : otherEnd(link).title }}</span>
        <Popconfirm
          v-if="editable && isArtifactKind(otherEnd(link).kind)"
          :title="`解除与 ${otherEnd(link).code} 的关系？`"
          ok-text="解除"
          cancel-text="取消"
          @confirm="remove(link)"
        >
          <Button
            type="text"
            size="small"
            :aria-label="`解除与 ${otherEnd(link).code} 的关系`"
          >
            <template #icon>
              <DisconnectOutlined aria-hidden="true" />
            </template>
          </Button>
        </Popconfirm>
      </li>
    </ul>
  </DetailSection>
</template>

<style scoped>
.chain {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2) 0;
}

.chain li {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-1);
}

.chain li + li::before {
  width: var(--space-3);
  height: 1px;
  margin-inline: var(--space-1) 0;
  background: var(--color-border-strong);
  content: "";
}

.node {
  padding: 1px var(--space-2);
  border: 1px solid var(--color-border-strong);
  border-radius: var(--space-1);
  background: var(--color-surface);
  color: var(--color-text);
  font-size: var(--font-sm);
  font-variant-numeric: tabular-nums;
  line-height: 22px;
  text-decoration: none;
  white-space: nowrap;
  transition: border-color 150ms ease-out;
}

a.node:hover {
  border-color: var(--color-primary);
  color: var(--color-primary-hover);
}

.flagged {
  border-color: var(--color-warning-border);
  background: var(--color-warning-soft);
  color: var(--color-warning);
}

.current {
  border-color: var(--color-primary);
  background: var(--color-primary);
  color: var(--color-surface);
  font-weight: 600;
}

.hint {
  margin-top: var(--space-2);
}

.add {
  display: grid;
  grid-template-columns: 1fr 160px;
  gap: var(--space-2);
  margin-top: var(--space-3);
}

.links {
  margin-top: var(--space-3);
  border-top: 1px solid var(--color-border);
}

.links li {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  min-height: 36px;
  border-bottom: 1px solid var(--color-border);
}

.rel {
  flex: none;
  width: 32px;
}

.title {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
