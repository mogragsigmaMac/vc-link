<script setup lang="ts">
import { Alert, Button, Input, Select } from "ant-design-vue";
import { computed, reactive, ref } from "vue";
import { getArtifact, saveArtifact } from "../../api/artifacts";
import { ApiError } from "../../api/client";
import { listPeople } from "../../api/session";
import type { Artifact, ArtifactKind, DesignKind } from "../../api/types";
import FormField from "../../components/FormField.vue";
import MarkdownEditor from "../../components/MarkdownEditor.vue";
import RefSelect from "../../components/RefSelect.vue";
import RevisionDiffModal from "../../components/RevisionDiffModal.vue";
import { useAction } from "../../composables/useAction";
import { confirmDiscard, useUnsavedGuard } from "../../composables/useDrawer";
import { useLoader } from "../../composables/useLoader";
import { DESIGN_KIND, STATUSES, statusOf } from "../../lib/labels";
import { draftOf, emptyDraft, toRequest, type Draft } from "./draft";
import { MODULES } from "./modules";

const props = defineProps<{
  project: string;
  kind: ArtifactKind;
  /** The item being edited. Leave it out to create one. */
  artifact?: Artifact;
  preset?: Partial<Draft>;
  /** Feedback that a new task fixes. */
  addresses?: string | null;
}>();
const emit = defineEmits<{ saved: [artifact: Artifact]; cancel: [] }>();
const { busy, run } = useAction();

const initial = props.artifact ? draftOf(props.artifact) : { ...emptyDraft(), ...props.preset };
const draft = reactive<Draft>({ ...initial });
const baseline = ref(JSON.stringify(initial));
const version = ref(props.artifact?.version ?? null);
const conflict = ref<{ base: number; current: number } | null>(null);
const comparing = ref(false);
const attempted = ref(false);

const saved = ref(false);
const dirty = computed(() => !saved.value && JSON.stringify(draft) !== baseline.value);
useUnsavedGuard(dirty);

const titleError = computed(() =>
  attempted.value && draft.title.trim() === "" ? "请填写标题。" : null,
);
const prdError = computed(() =>
  attempted.value && props.kind === "ui_spec" && draft.prd.length === 0
    ? "请选择这份规范所属的 PRD。"
    : null,
);

const people = useLoader(async () =>
  props.kind === "dev_task" ? listPeople(props.project) : [],
);
const assigneeOptions = computed(() =>
  (people.data.value ?? [])
    .filter((person) => person.role === "dev" || person.role === "admin")
    .map((person) => ({ value: person.name, label: person.name })),
);
const statusOptions = computed(() =>
  STATUSES[props.kind].map((value) => ({ value, label: statusOf(value).label })),
);
const designKinds = (Object.keys(DESIGN_KIND) as DesignKind[]).map((value) => ({
  value,
  label: DESIGN_KIND[value],
}));

async function submit(): Promise<void> {
  attempted.value = true;
  if (titleError.value !== null || prdError.value !== null) return;
  const request = toRequest(props.project, props.kind, draft);
  await run(
    async () => {
      const artifact = await saveArtifact(
        props.kind,
        props.artifact
          ? { ...request, ref: props.artifact.code, expected_version: version.value }
          : { ...request, addresses: props.addresses ?? null },
      );
      saved.value = true;
      emit("saved", artifact);
    },
    (error) => {
      const current = error instanceof ApiError ? error.body?.current_version : null;
      if (current == null || version.value === null) return false;
      conflict.value = { base: version.value, current };
      return true;
    },
  );
}

/** Drop this edit and start again from what is stored now. */
const loadLatest = () =>
  run(async () => {
    if (props.artifact === undefined) return;
    const latest = await getArtifact(props.project, props.artifact.code, props.kind);
    Object.assign(draft, draftOf(latest));
    baseline.value = JSON.stringify(draft);
    version.value = latest.version;
    conflict.value = null;
  });

/** Keep this text and save it on top of the newer version. */
function keepMine(): void {
  if (conflict.value === null) return;
  version.value = conflict.value.current;
  conflict.value = null;
  void submit();
}

async function cancel(): Promise<void> {
  if (dirty.value && !(await confirmDiscard())) return;
  saved.value = true;
  emit("cancel");
}
</script>

<template>
  <form
    class="artifact-form"
    novalidate
    @submit.prevent="submit"
  >
    <Alert
      v-if="conflict !== null"
      type="warning"
      show-icon
      role="alert"
      :message="`内容已被他人更新到 v${conflict.current}，你正在编辑的是 v${conflict.base}。`"
    >
      <template #description>
        <p>你的修改还没有保存，仍保留在下方。先查看差异，再决定保留哪一份。</p>
        <div class="form-actions conflict">
          <Button
            size="small"
            @click="comparing = true"
          >
            查看差异
          </Button>
          <Button
            size="small"
            @click="loadLatest"
          >
            重新加载 v{{ conflict.current }}
          </Button>
          <Button
            size="small"
            danger
            @click="keepMine"
          >
            用我的内容覆盖
          </Button>
        </div>
      </template>
    </Alert>
    <Alert
      v-if="addresses"
      type="info"
      show-icon
      :message="`保存后，这个任务会关联到反馈 ${addresses}。`"
    />
    <FormField
      v-slot="{ id }"
      label="标题"
      required
      :error="titleError"
    >
      <Input
        :id="id"
        v-model:value="draft.title"
        :maxlength="300"
      />
    </FormField>
    <FormField
      v-if="kind === 'ui_spec'"
      v-slot="{ id }"
      label="所属 PRD"
      required
      :error="prdError"
    >
      <RefSelect
        :id="id"
        v-model="draft.prd"
        :project="project"
        :kinds="['prd_item']"
        placeholder="选择 PRD"
      />
    </FormField>
    <div class="pair">
      <FormField
        v-slot="{ id }"
        label="状态"
      >
        <Select
          :id="id"
          v-model:value="draft.status"
          :options="statusOptions"
          :placeholder="statusOptions[0]?.label"
        />
      </FormField>
      <FormField
        v-if="kind === 'raw_requirement'"
        v-slot="{ id }"
        label="来源"
      >
        <Input
          :id="id"
          v-model:value="draft.source"
          placeholder="例如：客户访谈、内部会议"
        />
      </FormField>
      <FormField
        v-if="kind === 'system_design'"
        v-slot="{ id }"
        label="类型"
      >
        <Select
          :id="id"
          v-model:value="draft.design_kind"
          :options="designKinds"
        />
      </FormField>
      <FormField
        v-if="kind === 'dev_task'"
        v-slot="{ id }"
        label="负责人"
      >
        <Select
          :id="id"
          v-model:value="draft.assignee"
          :options="assigneeOptions"
          :loading="people.loading.value"
          placeholder="未指派"
          show-search
          allow-clear
        />
      </FormField>
    </div>
    <FormField
      v-slot="{ id }"
      :label="MODULES[kind].bodyTitle"
      :hint="
        kind === 'system_design' && draft.design_kind === 'ui_token_mapping'
          ? '写明 UI 规范中的颜色、字号、间距分别对应哪些前端 Token 与组件。'
          : undefined
      "
    >
      <MarkdownEditor
        :id="id"
        v-model="draft.body_md"
        :rows="kind === 'test_case' ? 3 : 10"
      />
    </FormField>
    <FormField
      v-if="kind === 'prd_item'"
      v-slot="{ id }"
      label="验收标准"
    >
      <MarkdownEditor
        :id="id"
        v-model="draft.acceptance_md"
        :rows="6"
      />
    </FormField>
    <template v-if="kind === 'test_case'">
      <FormField
        v-slot="{ id }"
        label="步骤"
      >
        <MarkdownEditor
          :id="id"
          v-model="draft.steps_md"
          :rows="5"
        />
      </FormField>
      <FormField
        v-slot="{ id }"
        label="预期结果"
      >
        <MarkdownEditor
          :id="id"
          v-model="draft.expected_md"
          :rows="4"
        />
      </FormField>
    </template>
    <FormField
      v-if="artifact"
      v-slot="{ id }"
      label="修改说明"
      hint="会显示在版本差异中，方便下游判断是否受影响。"
    >
      <Input
        :id="id"
        v-model:value="draft.change_note"
        placeholder="例如：补充 Key 吊销后的页面提示"
      />
    </FormField>
    <div class="form-actions">
      <Button
        type="primary"
        html-type="submit"
        :loading="busy"
      >
        {{ artifact ? "保存" : "创建" }}
      </Button>
      <Button @click="cancel">
        取消
      </Button>
    </div>
    <RevisionDiffModal
      v-if="comparing && conflict !== null && artifact"
      :project="project"
      :kind="kind"
      :code="artifact.code"
      :range="{ from: conflict.base, to: conflict.current }"
      @close="comparing = false"
    />
  </form>
</template>

<style scoped>
.artifact-form {
  display: grid;
  gap: var(--space-4);
}

.pair {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: var(--space-4);
}

.conflict {
  flex-wrap: wrap;
  margin-top: var(--space-2);
}
</style>
