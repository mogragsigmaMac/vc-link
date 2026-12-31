<script setup lang="ts">
import { PlusOutlined } from "@ant-design/icons-vue";
import { Button, Input, Modal } from "ant-design-vue";
import { computed, reactive, ref } from "vue";
import { RouterLink } from "vue-router";
import { archiveProject, createProject, listProjects } from "../../api/admin";
import type { Project } from "../../api/types";
import DataTable, { type Column } from "../../components/DataTable.vue";
import EmptyState from "../../components/EmptyState.vue";
import FormField from "../../components/FormField.vue";
import PageHeader from "../../components/PageHeader.vue";
import StatusTag from "../../components/StatusTag.vue";
import WorkPage from "../../components/WorkPage.vue";
import { useAction } from "../../composables/useAction";
import { useLoader } from "../../composables/useLoader";
import { statusOf } from "../../lib/labels";
import { toast } from "../../lib/toast";
import { refreshPrincipal } from "../../state/session";

const { busy, run } = useAction();
const projects = useLoader(listProjects);
const creating = ref(false);
const archiving = ref<Project | null>(null);
const draft = reactive({ key: "", name: "" });
const attempted = ref(false);

const KEY = /^[A-Z][A-Z0-9_-]{1,31}$/;
const errors = computed(() => ({
  key: attempted.value && !KEY.test(draft.key.trim().toUpperCase())
    ? "用 2 到 32 位字母、数字、下划线或短横线，以字母开头。"
    : null,
  name: attempted.value && draft.name.trim() === "" ? "请填写项目名称。" : null,
}));

const columns: Column<Project>[] = [
  { key: "key", title: "项目标识", width: 160, compare: (a, b) => a.key.localeCompare(b.key) },
  { key: "name", title: "名称" },
  { key: "status", title: "状态", width: 110 },
  { key: "actions", title: "操作", width: 160 },
];

function openCreate(): void {
  Object.assign(draft, { key: "", name: "" });
  attempted.value = false;
  creating.value = true;
}

/** The switcher reads projects from the session, so refresh both. */
const refresh = () => Promise.all([projects.reload(), refreshPrincipal()]);

async function create(): Promise<void> {
  attempted.value = true;
  if (errors.value.key !== null || errors.value.name !== null) return;
  await run(async () => {
    const project = await createProject(draft.key.trim().toUpperCase(), draft.name.trim());
    creating.value = false;
    toast.success(`已创建项目 ${project.name}`);
    await refresh();
  });
}

const archive = (project: Project) =>
  run(async () => {
    await archiveProject(project.key);
    archiving.value = null;
    toast.success(`已归档 ${project.name}`);
    await refresh();
  });
</script>

<template>
  <WorkPage>
    <PageHeader
      title="项目"
      description="每个项目有独立的条目、构建和反馈。归档后所有人只能查看。"
    >
      <template #actions>
        <Button
          type="primary"
          @click="openCreate"
        >
          <template #icon>
            <PlusOutlined aria-hidden="true" />
          </template>
          新建项目
        </Button>
      </template>
    </PageHeader>
    <DataTable
      label="项目"
      :columns="columns"
      :rows="projects.data.value"
      :row-key="(row) => row.key"
      :error="projects.error.value"
      :retry="projects.reload"
    >
      <template #cell-key="{ row }">
        <span class="mono">{{ row.key }}</span>
      </template>
      <template #cell-name="{ row }">
        {{ row.name }}
      </template>
      <template #cell-status="{ row }">
        <StatusTag v-bind="statusOf(row.status)" />
      </template>
      <template #cell-actions="{ row }">
        <span class="row-actions">
          <RouterLink :to="{ name: 'prds', params: { project: row.key } }">打开</RouterLink>
          <button
            v-if="row.status === 'active'"
            type="button"
            class="plain-button"
            :aria-label="`归档 ${row.name}`"
            @click="archiving = row"
          >归档</button>
        </span>
      </template>
      <template #empty>
        <EmptyState
          title="还没有项目"
          description="新建项目后，添加成员并为他们签发 Key。"
        >
          <Button @click="openCreate">
            新建项目
          </Button>
        </EmptyState>
      </template>
    </DataTable>
    <Modal
      v-model:open="creating"
      title="新建项目"
      ok-text="创建"
      :confirm-loading="busy"
      destroy-on-close
      @ok="create"
    >
      <form
        class="modal-form"
        @submit.prevent="create"
      >
        <FormField
          v-slot="{ id }"
          label="项目标识"
          required
          hint="CLI 和 MCP 用它指定项目，创建后不能修改。例如 VCL。"
          :error="errors.key"
        >
          <Input
            :id="id"
            v-model:value="draft.key"
            class="mono"
          />
        </FormField>
        <FormField
          v-slot="{ id }"
          label="名称"
          required
          :error="errors.name"
        >
          <Input
            :id="id"
            v-model:value="draft.name"
          />
        </FormField>
        <button
          type="submit"
          class="visually-hidden"
          tabindex="-1"
        >
          创建
        </button>
      </form>
    </Modal>
    <Modal
      :open="archiving !== null"
      :title="`归档 ${archiving?.name ?? ''}？`"
      ok-text="归档"
      ok-type="danger"
      :confirm-loading="busy"
      @ok="archiving && archive(archiving)"
      @cancel="archiving = null"
    >
      <p>归档后，所有人只能查看这个项目，不能再新建或修改条目。</p>
    </Modal>
  </WorkPage>
</template>

<style scoped>
.row-actions {
  display: flex;
  gap: var(--space-4);
}

.modal-form {
  display: grid;
  gap: var(--space-4);
}
</style>
