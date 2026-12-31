<script setup lang="ts">
import { FlagFilled, PlusOutlined } from "@ant-design/icons-vue";
import { Button, Select } from "ant-design-vue";
import { computed, ref } from "vue";
import { RouterLink } from "vue-router";
import { listArtifacts } from "../../api/artifacts";
import type { ArtifactKind, ArtifactRow, StatusValue } from "../../api/types";
import DataTable from "../../components/DataTable.vue";
import EmptyState from "../../components/EmptyState.vue";
import FilterBar from "../../components/FilterBar.vue";
import PageHeader from "../../components/PageHeader.vue";
import StatusTag from "../../components/StatusTag.vue";
import WorkPage from "../../components/WorkPage.vue";
import { useDrawer } from "../../composables/useDrawer";
import { useLoader } from "../../composables/useLoader";
import { formatTime } from "../../lib/format";
import { STATUSES, statusOf } from "../../lib/labels";
import { canWrite } from "../../lib/permissions";
import { itemRoute, KIND_PAGE } from "../../lib/routes";
import { isActive } from "../../state/project";
import { role } from "../../state/session";
import ArtifactDrawer from "./ArtifactDrawer.vue";
import CreateArtifactDrawer from "./CreateArtifactDrawer.vue";
import { artifactColumns, MODULES } from "./modules";
import { vLabel } from "../../lib/vLabel";

const props = defineProps<{ project: string; kind: ArtifactKind }>();
const module = computed(() => MODULES[props.kind]);
const writable = computed(() => canWrite(role.value, props.kind) && isActive(props.project));
const drawer = useDrawer();

const rows = useLoader(() => listArtifacts(props.project, props.kind));
const status = ref<StatusValue | "all">("all");
const keyword = ref("");
const facet = ref<string | undefined>();

const matching = computed(() => {
  const wanted = keyword.value.trim().toLowerCase();
  return (rows.data.value ?? []).filter(
    (row) =>
      (wanted === "" || `${row.code} ${row.title}`.toLowerCase().includes(wanted)) &&
      (facet.value === undefined || module.value.facet?.value(row) === facet.value),
  );
});
const shown = computed(() =>
  rows.data.value === null
    ? null
    : matching.value.filter((row) => status.value === "all" || row.status === status.value),
);
const statusOptions = computed(() => [
  { value: "all" as const, label: "全部", count: matching.value.length },
  ...STATUSES[props.kind].map((value) => ({
    value,
    label: statusOf(value).label,
    count: matching.value.filter((row) => row.status === value).length,
  })),
]);
const facetOptions = computed(() => {
  const describe = module.value.facet?.value;
  if (describe === undefined) return [];
  return [...new Set((rows.data.value ?? []).map(describe))]
    .sort((a, b) => a.localeCompare(b, "zh-CN"))
    .map((value) => ({ value, label: value }));
});

const VISIBLE_CODES = 3;
const chain = (row: ArtifactRow) => {
  const nodes = [...row.upstream, ...row.downstream];
  return { nodes: nodes.slice(0, VISIBLE_CODES), more: nodes.length - VISIBLE_CODES };
};

const changed = (): void => void rows.reload();
</script>

<template>
  <WorkPage>
    <PageHeader
      :title="KIND_PAGE[kind].title"
      :description="module.description"
    >
      <template #actions>
        <Button
          v-if="writable"
          type="primary"
          @click="drawer.create()"
        >
          <template #icon>
            <PlusOutlined aria-hidden="true" />
          </template>
          {{ module.create }}
        </Button>
      </template>
    </PageHeader>
    <FilterBar
      v-model:selected="status"
      v-model:keyword="keyword"
      :options="statusOptions"
      search-label="按编号或标题筛选"
    >
      <Select
        v-if="module.facet !== null"
        v-model:value="facet"
        v-label="`按${module.facet.title}筛选`"
        class="facet"
        :options="facetOptions"
        :placeholder="module.facet.title"
        allow-clear
      />
    </FilterBar>
    <DataTable
      :label="KIND_PAGE[kind].title"
      :columns="artifactColumns(kind)"
      :rows="shown"
      :row-key="(row) => row.code"
      :error="rows.error.value"
      :retry="rows.reload"
      :selected="drawer.openCode.value"
      :compact="drawer.isOpen.value"
      :open-row="(row) => drawer.open(row.code)"
    >
      <template #cell-code="{ row }">
        <RouterLink
          class="tabular"
          :to="itemRoute(project, kind, row.code)"
        >
          {{ row.code }}
        </RouterLink>
      </template>
      <template #cell-title="{ row }">
        {{ row.title }}
        <FlagFilled
          v-if="row.open_impact_flags.length > 0"
          class="flag"
          :title="`未确认影响：${row.open_impact_flags.join('、')}`"
          aria-label="有未确认的影响标记"
        />
      </template>
      <template #cell-status="{ row }">
        <StatusTag v-bind="statusOf(row.status)" />
      </template>
      <template #cell-facet="{ row }">
        {{ module.facet?.value(row) }}
      </template>
      <template #cell-trace="{ row }">
        <span
          v-if="chain(row).nodes.length === 0"
          class="muted"
        >未关联</span>
        <span
          v-else
          class="tabular"
        >{{ chain(row).nodes.map((node) => node.code).join(" → ") }}{{ chain(row).more > 0 ? ` 等 ${chain(row).nodes.length + chain(row).more} 项` : "" }}</span>
      </template>
      <template #cell-updated_at="{ row }">
        <time
          class="tabular"
          :datetime="row.updated_at"
        >{{ formatTime(row.updated_at) }}</time>
      </template>
      <template #empty>
        <EmptyState
          v-if="rows.data.value?.length"
          title="没有符合筛选条件的条目"
          description="换一个状态或关键词试试。"
        />
        <EmptyState
          v-else
          :title="`还没有${KIND_PAGE[kind].title}`"
          :description="module.empty"
        >
          <Button
            v-if="writable"
            @click="drawer.create()"
          >
            {{ module.create }}
          </Button>
        </EmptyState>
      </template>
    </DataTable>
    <template #drawer>
      <CreateArtifactDrawer
        v-if="drawer.creating.value"
        :project="project"
        :kind="kind"
        @saved="changed"
      />
      <ArtifactDrawer
        v-else-if="drawer.openCode.value !== null"
        :key="drawer.openCode.value"
        :project="project"
        :kind="kind"
        :code="drawer.openCode.value"
        :writable="writable"
        @changed="changed"
        @close="drawer.close"
      />
    </template>
  </WorkPage>
</template>

<style scoped>
.facet {
  width: 150px;
}

.flag {
  margin-left: var(--space-1);
  color: var(--color-warning);
}
</style>
