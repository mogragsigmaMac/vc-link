<script setup lang="ts">
import { computed, ref } from "vue";
import { RouterLink } from "vue-router";
import { listImpactFlags } from "../../api/qa";
import type { ImpactFlag } from "../../api/types";
import DataTable, { type Column } from "../../components/DataTable.vue";
import DetailDrawer from "../../components/DetailDrawer.vue";
import DetailSection from "../../components/DetailSection.vue";
import EmptyState from "../../components/EmptyState.vue";
import FactList from "../../components/FactList.vue";
import FilterBar from "../../components/FilterBar.vue";
import ImpactFlagList from "../../components/ImpactFlagList.vue";
import PageHeader from "../../components/PageHeader.vue";
import StatusTag from "../../components/StatusTag.vue";
import WorkPage from "../../components/WorkPage.vue";
import { useDrawer } from "../../composables/useDrawer";
import { useLoader } from "../../composables/useLoader";
import { formatTime } from "../../lib/format";
import { impactReason } from "../../lib/impact";
import { KIND, ROLE, statusOf } from "../../lib/labels";
import { codeRoute, itemRoute } from "../../lib/routes";

const props = defineProps<{ project: string }>();
const drawer = useDrawer();
const flags = useLoader(() => listImpactFlags(props.project, true));

type State = "open" | "acknowledged";
const state = ref<State | "all">("open");
const keyword = ref("");
const stateOf = (flag: ImpactFlag): State => (flag.acknowledged ? "acknowledged" : "open");
const matching = computed(() => {
  const wanted = keyword.value.trim().toLowerCase();
  return (flags.data.value ?? []).filter((flag) =>
    `${flag.code} ${flag.entity.code} ${flag.entity.title} ${flag.source.code}`
      .toLowerCase()
      .includes(wanted),
  );
});
const shown = computed(() =>
  flags.data.value === null
    ? null
    : matching.value.filter((flag) => state.value === "all" || stateOf(flag) === state.value),
);
const count = (wanted: State): number =>
  matching.value.filter((flag) => stateOf(flag) === wanted).length;
const options = computed(() => [
  { value: "open" as const, label: "待确认", count: count("open") },
  { value: "acknowledged" as const, label: "已确认", count: count("acknowledged") },
  { value: "all" as const, label: "全部", count: matching.value.length },
]);
const open = computed(
  () => flags.data.value?.find((flag) => flag.code === drawer.openCode.value) ?? null,
);

const columns: Column<ImpactFlag>[] = [
  { key: "code", title: "编号", width: 104 },
  { key: "entity", title: "受影响条目" },
  { key: "reason", title: "原因", width: 300, secondary: true },
  { key: "owner", title: "负责", width: 120, secondary: true },
  { key: "state", title: "状态", width: 92 },
  {
    key: "created_at",
    title: "产生时间",
    width: 150,
    compare: (a, b) => a.created_at.localeCompare(b.created_at),
  },
];
</script>

<template>
  <WorkPage>
    <PageHeader
      title="影响标记"
      description="上游 PRD 或 UI 规范变化后，下游负责人需要确认自己的条目是否要跟着改。"
    />
    <FilterBar
      v-model:selected="state"
      v-model:keyword="keyword"
      :options="options"
      search-label="按编号或条目筛选"
    />
    <DataTable
      label="影响标记"
      :columns="columns"
      :rows="shown"
      :row-key="(row) => row.code"
      :error="flags.error.value"
      :retry="flags.reload"
      :selected="drawer.openCode.value"
      :compact="drawer.isOpen.value"
      :open-row="(row) => drawer.open(row.code)"
    >
      <template #cell-code="{ row }">
        <RouterLink
          class="tabular"
          :to="itemRoute(project, 'impact_flag', row.code)"
        >
          {{ row.code }}
        </RouterLink>
      </template>
      <template #cell-entity="{ row }">
        <span class="tabular">{{ row.entity.code }}</span> {{ row.entity.title }}
      </template>
      <template #cell-reason="{ row }">
        {{ impactReason(row) }}
      </template>
      <template #cell-owner="{ row }">
        {{ row.assignee ?? ROLE[row.owner_role] }}
      </template>
      <template #cell-state="{ row }">
        <StatusTag
          :tone="row.acknowledged ? 'neutral' : 'warning'"
          :label="row.acknowledged ? '已确认' : '待确认'"
        />
      </template>
      <template #cell-created_at="{ row }">
        <time
          class="tabular"
          :datetime="row.created_at"
        >{{ formatTime(row.created_at) }}</time>
      </template>
      <template #empty>
        <EmptyState
          :title="state === 'open' ? '没有待确认的影响' : '没有影响标记'"
          description="PRD 或 UI 规范更新，或测试反馈回流到产品时，下游条目会出现在这里。"
        />
      </template>
    </DataTable>
    <template #drawer>
      <DetailDrawer
        v-if="drawer.openCode.value !== null"
        :key="drawer.openCode.value"
        :code="drawer.openCode.value"
        :title="open?.entity.title ?? '影响标记'"
        :loading="flags.data.value === null"
        :error="flags.data.value === null ? flags.error.value : null"
        :retry="flags.reload"
        @close="drawer.close"
      >
        <template v-if="open !== null">
          <FactList
            :facts="[
              {
                label: '受影响条目',
                value: `${KIND[open.entity.kind]} ${open.entity.code}`,
                to: codeRoute(project, open.entity.code) ?? undefined,
              },
              { label: '条目状态', value: statusOf(open.entity.status).label },
              { label: '负责', value: open.assignee ?? ROLE[open.owner_role] },
              { label: '产生时间', value: formatTime(open.created_at) },
              ...(open.acked_at === null
                ? []
                : [
                  { label: '确认人', value: open.acked_by ?? '系统' },
                  { label: '确认时间', value: formatTime(open.acked_at) },
                ]),
            ]"
          />
          <DetailSection title="处理">
            <ImpactFlagList
              :project="project"
              :flags="[open]"
              @changed="flags.reload"
            />
          </DetailSection>
        </template>
        <EmptyState
          v-else
          title="没有找到这个影响标记"
          description="请检查编号是否属于当前项目。"
        />
      </DetailDrawer>
    </template>
  </WorkPage>
</template>
