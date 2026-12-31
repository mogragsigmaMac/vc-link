<script setup lang="ts">
import { computed, ref } from "vue";
import { RouterLink, useRouter } from "vue-router";
import { fetchInbox } from "../api/session";
import type { InboxProject, Role } from "../api/types";
import DataTable, { type Column } from "../components/DataTable.vue";
import EmptyState from "../components/EmptyState.vue";
import ErrorNotice from "../components/ErrorNotice.vue";
import FilterBar from "../components/FilterBar.vue";
import PageHeader from "../components/PageHeader.vue";
import StatusTag from "../components/StatusTag.vue";
import WorkPage from "../components/WorkPage.vue";
import { useLoader } from "../composables/useLoader";
import { formatTime } from "../lib/format";
import { impactReason } from "../lib/impact";
import { KIND, ROLE, SEVERITY, statusOf, type Tone } from "../lib/labels";
import { itemRoute } from "../lib/routes";
import { projects } from "../state/project";
import { role } from "../state/session";

type TodoKind = "test_feedback" | "impact_flag" | "dev_task";

interface Todo {
  kind: TodoKind;
  code: string;
  title: string;
  detail: string;
  /** The role that has to act. Only an admin sees more than one. */
  owner: Role;
  action: string;
  status: { label: string; tone: Tone };
  time: string;
}

const router = useRouter();
const inbox = useLoader(fetchInbox);
const kind = ref<TodoKind | "all">("all");

const FEEDBACK_ACTION = { route: "判断问题类别并分流", resolve: "修复后标记", verify: "在新构建上复验" };

function todosOf(items: Pick<InboxProject, "feedback" | "impact_flags" | "dev_tasks">, owner: Role) {
  const todos: Todo[] = [];
  for (const item of items.feedback ?? []) {
    todos.push({
      kind: "test_feedback",
      code: item.code,
      title: item.title,
      detail: `严重度${SEVERITY[item.severity].label} · 构建 ${item.build_ref ?? "未知"}`,
      owner,
      action: item.next_action === null ? "" : FEEDBACK_ACTION[item.next_action],
      status: statusOf(item.status),
      time: item.updated_at,
    });
  }
  for (const item of items.impact_flags ?? []) {
    todos.push({
      kind: "impact_flag",
      code: item.code,
      title: `${item.entity.code} ${item.entity.title}`,
      detail: impactReason(item),
      owner,
      action: "确认是否需要改动",
      status: { label: "待确认", tone: "warning" },
      time: item.created_at,
    });
  }
  for (const item of items.dev_tasks ?? []) {
    todos.push({
      kind: "dev_task",
      code: item.code,
      title: item.title,
      detail: `负责人 ${item.assignee ?? "未指派"}`,
      owner,
      action: "完成任务",
      status: statusOf(item.status),
      time: item.updated_at,
    });
  }
  return todos;
}

const groups = computed(() =>
  (inbox.data.value?.projects ?? []).map((group) => ({
    project: group.project,
    name: projects.value.find((item) => item.key === group.project)?.name ?? group.project,
    todos: group.by_role
      ? [
          ...todosOf(group.by_role.pm, "pm"),
          ...todosOf(group.by_role.dev, "dev"),
          ...todosOf(group.by_role.qa, "qa"),
        ]
      : todosOf(group, role.value),
  })),
);
const all = computed(() => groups.value.flatMap((group) => group.todos));
const shown = computed(() =>
  groups.value
    .map((group) => ({
      ...group,
      todos: group.todos.filter((todo) => kind.value === "all" || todo.kind === kind.value),
    }))
    .filter((group) => group.todos.length > 0),
);
const options = computed(() => [
  { value: "all" as const, label: "全部", count: all.value.length },
  ...(["test_feedback", "impact_flag", "dev_task"] as const).map((value) => ({
    value,
    label: KIND[value],
    count: all.value.filter((todo) => todo.kind === value).length,
  })),
]);

const columns = computed<Column<Todo>[]>(() => [
  { key: "code", title: "编号", width: 104 },
  { key: "title", title: "事项" },
  ...(role.value === "admin" ? [{ key: "owner", title: "处理角色", width: 92 }] : []),
  { key: "action", title: "下一步", width: 170 },
  { key: "status", title: "状态", width: 104 },
  { key: "time", title: "更新时间", width: 150, compare: (a, b) => a.time.localeCompare(b.time) },
]);
</script>

<template>
  <WorkPage>
    <PageHeader
      title="收件箱"
      description="所有项目中等待你处理的反馈、影响标记和任务。处理完成后会自动移出。"
    />
    <FilterBar
      v-model:selected="kind"
      :options="options"
    />
    <ErrorNotice
      v-if="inbox.error.value"
      :error="inbox.error.value"
      :retry="inbox.reload"
    />
    <DataTable
      v-else-if="inbox.data.value === null"
      label="收件箱"
      :columns="columns"
      :rows="null"
      :row-key="(row) => row.code"
    />
    <div
      v-else-if="shown.length === 0"
      class="clear"
    >
      <EmptyState
        :title="all.length === 0 ? '没有待办' : '这一类没有待办'"
        :description="
          projects.length === 0
            ? '你还没有加入任何项目，请联系超管添加。'
            : '有新的反馈、影响标记或任务需要你处理时，会出现在这里。'
        "
      />
    </div>
    <section
      v-for="group in shown"
      :key="group.project"
      :aria-label="group.name"
    >
      <h2 class="section-title">
        {{ group.name }} <span class="muted tabular">{{ group.project }}</span>
      </h2>
      <DataTable
        :label="`${group.name} 待办`"
        :columns="columns"
        :rows="group.todos"
        :row-key="(row) => `${row.owner}:${row.code}`"
        :open-row="(row) => router.push(itemRoute(group.project, row.kind, row.code))"
      >
        <template #cell-code="{ row }">
          <RouterLink
            class="tabular"
            :to="itemRoute(group.project, row.kind, row.code)"
          >
            {{ row.code }}
          </RouterLink>
        </template>
        <template #cell-title="{ row }">
          {{ row.title }}
          <div class="detail muted">
            {{ row.detail }}
          </div>
        </template>
        <template #cell-owner="{ row }">
          {{ ROLE[row.owner] }}
        </template>
        <template #cell-action="{ row }">
          {{ row.action }}
        </template>
        <template #cell-status="{ row }">
          <StatusTag v-bind="row.status" />
        </template>
        <template #cell-time="{ row }">
          <time
            class="tabular"
            :datetime="row.time"
          >{{ formatTime(row.time) }}</time>
        </template>
      </DataTable>
    </section>
  </WorkPage>
</template>

<style scoped>
section + section {
  margin-top: var(--space-6);
}

h2 {
  margin-bottom: var(--space-2);
}

h2 .muted {
  margin-left: var(--space-1);
  font-weight: 400;
}

.detail {
  font-size: var(--font-xs);
}

.clear {
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  background: var(--color-surface);
}
</style>
