<script setup lang="ts">
import { PlusOutlined } from "@ant-design/icons-vue";
import { Button, Select } from "ant-design-vue";
import { computed, ref } from "vue";
import { RouterLink } from "vue-router";
import { listFeedback } from "../../api/qa";
import type { Baseline, Feedback, FeedbackStatus, FeedbackSummary } from "../../api/types";
import DataTable, { type Column } from "../../components/DataTable.vue";
import DetailDrawer from "../../components/DetailDrawer.vue";
import EmptyState from "../../components/EmptyState.vue";
import FilterBar from "../../components/FilterBar.vue";
import PageHeader from "../../components/PageHeader.vue";
import StatusTag from "../../components/StatusTag.vue";
import WorkPage from "../../components/WorkPage.vue";
import { useDrawer } from "../../composables/useDrawer";
import { useLoader } from "../../composables/useLoader";
import { formatTime } from "../../lib/format";
import { BASELINE, CATEGORY, SEVERITY, statusOf } from "../../lib/labels";
import { canWrite } from "../../lib/permissions";
import { itemRoute } from "../../lib/routes";
import { toast } from "../../lib/toast";
import { isActive } from "../../state/project";
import { role } from "../../state/session";
import FeedbackDrawer from "./FeedbackDrawer.vue";
import FeedbackForm from "./FeedbackForm.vue";
import { vLabel } from "../../lib/vLabel";

const props = defineProps<{ project: string }>();
const writable = computed(() => canWrite(role.value, "qa") && isActive(props.project));
const drawer = useDrawer();
const feedback = useLoader(() => listFeedback(props.project));

type Stage = "submitted" | "fixing" | "fixed" | "closed";
const STAGE: Record<FeedbackStatus, Stage> = {
  submitted: "submitted",
  routed_pm: "fixing",
  routed_dev: "fixing",
  reopened: "fixing",
  fixed: "fixed",
  verified: "closed",
  duplicate: "closed",
  rejected: "closed",
};
const stage = ref<Stage | "all">("all");
const keyword = ref("");
const baseline = ref<Baseline | undefined>();
const baselineOptions = (Object.keys(BASELINE) as Baseline[]).map((value) => ({
  value,
  label: BASELINE[value],
}));

const matching = computed(() => {
  const wanted = keyword.value.trim().toLowerCase();
  return (feedback.data.value ?? []).filter(
    (item) =>
      `${item.code} ${item.title}`.toLowerCase().includes(wanted) &&
      (baseline.value === undefined || item.baseline === baseline.value),
  );
});
const shown = computed(() =>
  feedback.data.value === null
    ? null
    : matching.value.filter((item) => stage.value === "all" || STAGE[item.status] === stage.value),
);
const options = computed(() => [
  { value: "all" as const, label: "全部", count: matching.value.length },
  ...([
    ["submitted", "待分流"],
    ["fixing", "处理中"],
    ["fixed", "待复验"],
    ["closed", "已关闭"],
  ] as const).map(([value, label]) => ({
    value,
    label,
    count: matching.value.filter((item) => STAGE[item.status] === value).length,
  })),
]);

/** No sorting on the first columns: the server already puts new and severe problems first. */
const columns: Column<FeedbackSummary>[] = [
  { key: "code", title: "编号", width: 92 },
  { key: "title", title: "问题" },
  { key: "baseline", title: "基线对比", width: 100 },
  { key: "severity", title: "严重度", width: 76 },
  { key: "status", title: "状态", width: 108 },
  { key: "category", title: "类别", width: 130, secondary: true },
  { key: "build", title: "构建", width: 140, secondary: true },
  {
    key: "updated_at",
    title: "更新时间",
    width: 150,
    secondary: true,
    compare: (a, b) => a.updated_at.localeCompare(b.updated_at),
  },
];

async function submitted(item: Feedback): Promise<void> {
  toast.success(`已提交 ${item.code}`);
  void feedback.reload();
  await drawer.open(item.code);
}
</script>

<template>
  <WorkPage>
    <PageHeader
      title="测试反馈"
      description="带证据的问题，按产品缺陷或实现缺陷分流，修复并复验后关闭。本版新增的问题排在前面。"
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
          提交反馈
        </Button>
      </template>
    </PageHeader>
    <FilterBar
      v-model:selected="stage"
      v-model:keyword="keyword"
      :options="options"
      search-label="按编号或标题筛选"
    >
      <Select
        v-model:value="baseline"
        v-label="'按基线对比筛选'"
        class="baseline"
        :options="baselineOptions"
        placeholder="基线对比"
        allow-clear
      />
    </FilterBar>
    <DataTable
      label="测试反馈"
      :columns="columns"
      :rows="shown"
      :row-key="(row) => row.code"
      :error="feedback.error.value"
      :retry="feedback.reload"
      :selected="drawer.openCode.value"
      :compact="drawer.isOpen.value"
      :open-row="(row) => drawer.open(row.code)"
    >
      <template #cell-code="{ row }">
        <RouterLink
          class="tabular"
          :to="itemRoute(project, 'test_feedback', row.code)"
        >
          {{ row.code }}
        </RouterLink>
      </template>
      <template #cell-title="{ row }">
        {{ row.title }}
      </template>
      <template #cell-baseline="{ row }">
        <StatusTag
          :tone="row.baseline === 'new' ? 'info' : 'neutral'"
          :label="BASELINE[row.baseline]"
        />
      </template>
      <template #cell-severity="{ row }">
        <StatusTag v-bind="SEVERITY[row.severity]" />
      </template>
      <template #cell-status="{ row }">
        <StatusTag v-bind="statusOf(row.status)" />
      </template>
      <template #cell-category="{ row }">
        {{ CATEGORY[row.category] }}
      </template>
      <template #cell-build="{ row }">
        <span class="mono">{{ row.build_ref ?? "未知" }}</span>
      </template>
      <template #cell-updated_at="{ row }">
        <time
          class="tabular"
          :datetime="row.updated_at"
        >{{ formatTime(row.updated_at) }}</time>
      </template>
      <template #empty>
        <EmptyState
          v-if="feedback.data.value?.length"
          title="没有符合筛选条件的反馈"
          description="换一个状态或关键词试试。"
        />
        <EmptyState
          v-else
          title="还没有测试反馈"
          description="测试在构建上发现问题后，带着复现步骤和证据在这里提交。"
        >
          <Button
            v-if="writable"
            @click="drawer.create()"
          >
            提交反馈
          </Button>
        </EmptyState>
      </template>
    </DataTable>
    <template #drawer>
      <DetailDrawer
        v-if="drawer.creating.value"
        title="提交反馈"
        wide
        @close="drawer.close"
      >
        <FeedbackForm
          :project="project"
          @saved="submitted"
          @cancel="drawer.close"
        />
      </DetailDrawer>
      <FeedbackDrawer
        v-else-if="drawer.openCode.value !== null"
        :key="drawer.openCode.value"
        :project="project"
        :code="drawer.openCode.value"
        @changed="feedback.reload"
        @close="drawer.close"
      />
    </template>
  </WorkPage>
</template>

<style scoped>
.baseline {
  width: 130px;
}
</style>
