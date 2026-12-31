<script setup lang="ts">
import { CloseOutlined, PlusOutlined } from "@ant-design/icons-vue";
import { AutoComplete, Button, Modal, Select } from "ant-design-vue";
import { computed, reactive, ref } from "vue";
import { addMember, disableUser, listUsers, removeMember, setUserRole } from "../../api/admin";
import type { AdminUser, Role } from "../../api/types";
import DataTable, { type Column } from "../../components/DataTable.vue";
import EmptyState from "../../components/EmptyState.vue";
import FilterBar from "../../components/FilterBar.vue";
import FormField from "../../components/FormField.vue";
import PageHeader from "../../components/PageHeader.vue";
import StatusTag from "../../components/StatusTag.vue";
import WorkPage from "../../components/WorkPage.vue";
import { useAction } from "../../composables/useAction";
import { useLoader } from "../../composables/useLoader";
import { ROLE, statusOf } from "../../lib/labels";
import { toast } from "../../lib/toast";
import { projects } from "../../state/project";
import { refreshPrincipal, session } from "../../state/session";
import { vLabel } from "../../lib/vLabel";

const { busy, run } = useAction();
const users = useLoader(listUsers);
const ROLES = Object.keys(ROLE) as Role[];
const roleOptions = ROLES.map((value) => ({ value, label: ROLE[value] }));

const roleFilter = ref<Role | "all">("all");
const keyword = ref("");
const matching = computed(() => {
  const wanted = keyword.value.trim().toLowerCase();
  return (users.data.value ?? []).filter((user) => user.name.toLowerCase().includes(wanted));
});
const shown = computed(() =>
  users.data.value === null
    ? null
    : matching.value.filter((user) => roleFilter.value === "all" || user.role === roleFilter.value),
);
const options = computed(() => [
  { value: "all" as const, label: "全部", count: matching.value.length },
  ...ROLES.map((value) => ({
    value,
    label: ROLE[value],
    count: matching.value.filter((user) => user.role === value).length,
  })),
]);

const columns: Column<AdminUser>[] = [
  { key: "name", title: "成员", width: 180, compare: (a, b) => a.name.localeCompare(b.name, "zh-CN") },
  { key: "role", title: "角色", width: 130 },
  { key: "projects", title: "项目" },
  { key: "status", title: "状态", width: 100 },
  { key: "actions", title: "操作", width: 170 },
];

const adding = ref(false);
const attempted = ref(false);
const draft = reactive({
  user: "",
  role: "dev" as Role,
  project: undefined as string | undefined,
});
const known = computed(() => users.data.value?.find((user) => user.name === draft.user.trim()));
const nameOptions = computed(() =>
  (users.data.value ?? [])
    .filter((user) => user.status === "active" && user.name.includes(draft.user.trim()))
    .map((user) => ({ value: user.name })),
);
const projectOptions = computed(() =>
  projects.value
    .filter((project) => project.status === "active")
    .map((project) => ({ value: project.key, label: `${project.name}（${project.key}）` })),
);

function openAdd(user?: AdminUser): void {
  Object.assign(draft, {
    user: user?.name ?? "",
    role: user?.role ?? "dev",
    project: undefined,
  });
  attempted.value = false;
  adding.value = true;
}

async function add(): Promise<void> {
  attempted.value = true;
  const { project } = draft;
  const user = draft.user.trim();
  if (user === "" || project === undefined) return;
  await run(async () => {
    // One person has one role everywhere, so an existing member keeps theirs.
    await addMember(project, user, known.value?.role ?? draft.role);
    adding.value = false;
    toast.success(`${user} 已加入 ${project}`);
    await users.reload();
  });
}

const pending = ref<{ title: string; text: string; confirm: string; work: () => Promise<void> } | null>(
  null,
);
const confirm = () =>
  run(async () => {
    if (pending.value === null) return;
    await pending.value.work();
    pending.value = null;
    await users.reload();
  });

function changeRole(user: AdminUser, next: unknown): void {
  const chosen = ROLES.find((item) => item === next);
  if (chosen === undefined || chosen === user.role) return;
  pending.value = {
    title: `把 ${user.name} 改为${ROLE[chosen]}？`,
    text: `角色在所有项目中生效。${user.name} 的 Web、MCP 和 CLI 权限会立即改变。`,
    confirm: "更改角色",
    work: async () => {
      await setUserRole(user.name, chosen);
      toast.success(`${user.name} 现在是${ROLE[chosen]}`);
      if (user.user_id === session.principal?.user.id) await refreshPrincipal();
    },
  };
}

function askRemove(user: AdminUser, project: string): void {
  pending.value = {
    title: `把 ${user.name} 移出 ${project}？`,
    text: "移出后不能再查看这个项目，已创建的条目会保留。",
    confirm: "移出项目",
    work: async () => {
      await removeMember(project, user.name);
      toast.success(`${user.name} 已移出 ${project}`);
    },
  };
}

function askDisable(user: AdminUser): void {
  pending.value = {
    title: `停用 ${user.name}？`,
    text: "停用后，这个人的所有 Key 和 Web 会话立即失效。",
    confirm: "停用",
    work: async () => {
      await disableUser(user.name);
      toast.success(`${user.name} 已停用`);
    },
  };
}
</script>

<template>
  <WorkPage>
    <PageHeader
      title="成员与角色"
      description="每个人只有一个角色，在所有项目中生效。加入项目后才能查看它，超管可以访问全部项目。"
    >
      <template #actions>
        <Button
          type="primary"
          @click="openAdd()"
        >
          <template #icon>
            <PlusOutlined aria-hidden="true" />
          </template>
          添加成员
        </Button>
      </template>
    </PageHeader>
    <FilterBar
      v-model:selected="roleFilter"
      v-model:keyword="keyword"
      :options="options"
      search-label="按姓名筛选"
    />
    <DataTable
      label="成员"
      :columns="columns"
      :rows="shown"
      :row-key="(row) => row.user_id"
      :error="users.error.value"
      :retry="users.reload"
    >
      <template #cell-name="{ row }">
        {{ row.name }}
        <span
          v-if="row.user_id === session.principal?.user.id"
          class="muted"
        >（你）</span>
      </template>
      <template #cell-role="{ row }">
        <Select
          v-if="row.status === 'active'"
          v-label="`${row.name} 的角色`"
          size="small"
          class="role"
          :value="row.role"
          :options="roleOptions"
          @change="(next: unknown) => changeRole(row, next)"
        />
        <span
          v-else
          class="muted"
        >{{ ROLE[row.role] }}</span>
      </template>
      <template #cell-projects="{ row }">
        <span
          v-if="row.role === 'admin'"
          class="muted"
        >全部项目</span>
        <span
          v-else-if="row.projects.length === 0"
          class="muted"
        >未加入项目</span>
        <ul
          v-else
          class="memberships"
        >
          <li
            v-for="project in row.projects"
            :key="project.key"
          >
            {{ project.name }}
            <button
              type="button"
              :aria-label="`把 ${row.name} 移出 ${project.key}`"
              @click="askRemove(row, project.key)"
            >
              <CloseOutlined aria-hidden="true" />
            </button>
          </li>
        </ul>
      </template>
      <template #cell-status="{ row }">
        <StatusTag v-bind="statusOf(row.status)" />
      </template>
      <template #cell-actions="{ row }">
        <span
          v-if="row.status === 'active'"
          class="row-actions"
        >
          <button
            v-if="row.role !== 'admin'"
            type="button"
            class="plain-button"
            :aria-label="`把 ${row.name} 加入项目`"
            @click="openAdd(row)"
          >加入项目</button>
          <button
            type="button"
            class="plain-button"
            :aria-label="`停用 ${row.name}`"
            @click="askDisable(row)"
          >停用</button>
        </span>
      </template>
      <template #empty>
        <EmptyState
          title="没有符合条件的成员"
          description="换一个角色或姓名试试，或添加新成员。"
        />
      </template>
    </DataTable>
    <Modal
      v-model:open="adding"
      title="添加成员"
      ok-text="添加"
      :confirm-loading="busy"
      @ok="add"
    >
      <form
        class="modal-form"
        @submit.prevent="add"
      >
        <FormField
          v-slot="{ id }"
          label="姓名"
          required
          :hint="known ? `已有成员，角色为${ROLE[known.role]}。` : '输入新姓名会创建这个成员。'"
          :error="attempted && draft.user.trim() === '' ? '请填写姓名。' : null"
        >
          <AutoComplete
            :id="id"
            v-model:value="draft.user"
            :options="nameOptions"
          />
        </FormField>
        <FormField
          v-if="!known"
          v-slot="{ id }"
          label="角色"
          required
        >
          <Select
            :id="id"
            v-model:value="draft.role"
            :options="roleOptions"
          />
        </FormField>
        <FormField
          v-slot="{ id }"
          label="加入项目"
          required
          :error="attempted && draft.project === undefined ? '请选择项目。' : null"
        >
          <Select
            :id="id"
            v-model:value="draft.project"
            :options="projectOptions"
            placeholder="选择项目"
            option-filter-prop="label"
            show-search
          />
        </FormField>
      </form>
    </Modal>
    <Modal
      :open="pending !== null"
      :title="pending?.title"
      :ok-text="pending?.confirm"
      :confirm-loading="busy"
      @ok="confirm"
      @cancel="pending = null"
    >
      <p>{{ pending?.text }}</p>
    </Modal>
  </WorkPage>
</template>

<style scoped>
.role {
  width: 84px;
}

.memberships {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-1) var(--space-2);
}

.memberships li {
  display: inline-flex;
  align-items: center;
  gap: var(--space-1);
  padding: 0 var(--space-1) 0 var(--space-2);
  border: 1px solid var(--color-border);
  border-radius: var(--space-1);
  font-size: var(--font-sm);
}

.memberships button {
  width: 18px;
  height: 18px;
  padding: 0;
  border: 0;
  border-radius: var(--space-1);
  background: none;
  color: var(--color-text-secondary);
  font-size: 10px;
  cursor: pointer;
}

.memberships button:hover {
  background: var(--color-canvas);
  color: var(--color-text);
}

.row-actions {
  display: flex;
  gap: var(--space-4);
}

.modal-form {
  display: grid;
  gap: var(--space-4);
}
</style>
