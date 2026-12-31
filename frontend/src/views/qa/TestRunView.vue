<script setup lang="ts">
import { PlusOutlined } from "@ant-design/icons-vue";
import { Button } from "ant-design-vue";
import { computed, ref } from "vue";
import { RouterLink } from "vue-router";
import { listTestRuns } from "../../api/qa";
import type { TestRun, TestRunSummary } from "../../api/types";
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
import { canWrite } from "../../lib/permissions";
import { itemRoute } from "../../lib/routes";
import { toast } from "../../lib/toast";
import { isActive } from "../../state/project";
import { role } from "../../state/session";
import TestRunDrawer from "./TestRunDrawer.vue";
import TestRunForm from "./TestRunForm.vue";

const props = defineProps<{ project: string }>();
const writable = computed(() => canWrite(role.value, "qa") && isActive(props.project));
const drawer = useDrawer();
const runs = useLoader(() => listTestRuns(props.project));

type Outcome = "clean" | "problems";
const outcome = ref<Outcome | "all">("all");
const keyword = ref("");
const outcomeOf = ({ counts }: TestRunSummary): Outcome =>
  counts.failed + counts.blocked > 0 ? "problems" : "clean";

const matching = computed(() => {
  const wanted = keyword.value.trim().toLowerCase();
  return (runs.data.value ?? []).filter((run) =>
    `${run.code} ${run.build_ref ?? ""}`.toLowerCase().includes(wanted),
  );
});
const shown = computed(() =>
  runs.data.value === null
    ? null
    : matching.value.filter((run) => outcome.value === "all" || outcomeOf(run) === outcome.value),
);
const options = computed(() => [
  { value: "all" as const, label: "全部", count: matching.value.length },
  ...([
    ["problems", "有失败或受阻"],
    ["clean", "全部通过"],
  ] as const).map(([value, label]) => ({
    value,
    label,
    count: matching.value.filter((run) => outcomeOf(run) === value).length,
  })),
]);

const columns: Column<TestRunSummary>[] = [
  { key: "code", title: "编号", width: 104 },
  { key: "build", title: "构建" },
  { key: "baseline", title: "对比基线", width: 170, secondary: true },
  { key: "counts", title: "结果", width: 200 },
  { key: "by", title: "提交人", width: 100, secondary: true },
  {
    key: "created_at",
    title: "提交时间",
    width: 150,
    secondary: true,
    compare: (a, b) => a.created_at.localeCompare(b.created_at),
  },
];

async function submitted(run: TestRun): Promise<void> {
  toast.success(`已提交 ${run.code}`);
  void runs.reload();
  await drawer.open(run.code);
}
</script>

<template>
  <WorkPage>
    <PageHeader
      title="测试运行"
      description="在真实构建上逐条运行用例的结果与证据。四个角色都可以查看。"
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
          提交测试运行
        </Button>
      </template>
    </PageHeader>
    <FilterBar
      v-model:selected="outcome"
      v-model:keyword="keyword"
      :options="options"
      search-label="按编号或构建筛选"
    />
    <DataTable
      label="测试运行"
      :columns="columns"
      :rows="shown"
      :row-key="(row) => row.code"
      :error="runs.error.value"
      :retry="runs.reload"
      :selected="drawer.openCode.value"
      :compact="drawer.isOpen.value"
      :open-row="(row) => drawer.open(row.code)"
    >
      <template #cell-code="{ row }">
        <RouterLink
          class="tabular"
          :to="itemRoute(project, 'test_run', row.code)"
        >
          {{ row.code }}
        </RouterLink>
      </template>
      <template #cell-build="{ row }">
        <span class="mono">{{ row.build_ref ?? "未知" }}</span>
      </template>
      <template #cell-baseline="{ row }">
        <span
          v-if="row.baseline_ref"
          class="mono"
        >{{ row.baseline_ref }}</span>
        <span
          v-else
          class="muted"
        >没有基线</span>
      </template>
      <template #cell-counts="{ row }">
        <span class="counts">
          <StatusTag
            v-if="row.counts.passed > 0"
            tone="success"
            :label="`通过 ${row.counts.passed}`"
          />
          <StatusTag
            v-if="row.counts.failed > 0"
            tone="danger"
            :label="`失败 ${row.counts.failed}`"
          />
          <StatusTag
            v-if="row.counts.blocked > 0"
            tone="warning"
            :label="`受阻 ${row.counts.blocked}`"
          />
        </span>
      </template>
      <template #cell-by="{ row }">
        {{ row.submitted_by ?? "未知" }}
      </template>
      <template #cell-created_at="{ row }">
        <time
          class="tabular"
          :datetime="row.created_at"
        >{{ formatTime(row.created_at) }}</time>
      </template>
      <template #empty>
        <EmptyState
          v-if="runs.data.value?.length"
          title="没有符合筛选条件的测试运行"
          description="换一个结果或关键词试试。"
        />
        <EmptyState
          v-else
          title="还没有测试运行"
          description="测试在登记的构建上运行用例后，带着截图或日志在这里提交结果。"
        >
          <Button
            v-if="writable"
            @click="drawer.create()"
          >
            提交测试运行
          </Button>
        </EmptyState>
      </template>
    </DataTable>
    <template #drawer>
      <DetailDrawer
        v-if="drawer.creating.value"
        title="提交测试运行"
        wide
        @close="drawer.close"
      >
        <TestRunForm
          :project="project"
          @saved="submitted"
          @cancel="drawer.close"
        />
      </DetailDrawer>
      <TestRunDrawer
        v-else-if="drawer.openCode.value !== null"
        :key="drawer.openCode.value"
        :project="project"
        :code="drawer.openCode.value"
        :writable="writable"
        @close="drawer.close"
      />
    </template>
  </WorkPage>
</template>

<style scoped>
.counts {
  display: flex;
  gap: var(--space-1);
}
</style>
