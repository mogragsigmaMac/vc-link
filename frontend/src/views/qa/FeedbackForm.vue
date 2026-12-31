<script setup lang="ts">
import { Button, Input, RadioButton, RadioGroup, Select, Textarea } from "ant-design-vue";
import { computed, reactive, ref } from "vue";
import { useRoute } from "vue-router";
import { listTestRuns, submitFeedback } from "../../api/qa";
import type { Baseline, Feedback, FeedbackCategory, Severity } from "../../api/types";
import BuildSelect from "../../components/BuildSelect.vue";
import EvidencePicker from "../../components/EvidencePicker.vue";
import FormField from "../../components/FormField.vue";
import RefSelect from "../../components/RefSelect.vue";
import { useAction } from "../../composables/useAction";
import { useUnsavedGuard } from "../../composables/useDrawer";
import { useLoader } from "../../composables/useLoader";
import { submissionKey } from "../../lib/format";
import { BASELINE, CATEGORY, SEVERITY } from "../../lib/labels";
import { TARGET_KINDS } from "./routing";

const props = defineProps<{ project: string }>();
const emit = defineEmits<{ saved: [feedback: Feedback]; cancel: [] }>();
const { busy, run } = useAction();
const route = useRoute();
const preset = (name: string): string | null => {
  const value = route.query[name];
  return typeof value === "string" ? value : null;
};

const presetCase = preset("case");
const draft = reactive({
  title: "",
  build: preset("build"),
  baselineBuild: null as string | null,
  baseline: "new" as Baseline,
  severity: "medium" as Severity,
  steps: "",
  expected: "",
  actual: "",
  evidence: [] as string[],
  run: preset("run") ?? undefined,
  testCase: presetCase === null ? [] : [presetCase],
  category: "unclassified" as FeedbackCategory,
  targets: [] as string[],
});
const attempted = ref(false);
const saved = ref(false);
const idempotencyKey = submissionKey();
useUnsavedGuard(
  computed(
    () =>
      !saved.value &&
      (`${draft.title}${draft.steps}${draft.expected}${draft.actual}` !== "" ||
        draft.evidence.length > 0),
  ),
);

const steps = computed(() =>
  draft.steps
    .split("\n")
    .map((line) => line.replace(/^\s*\d+[.、)]\s*/, "").trim())
    .filter((line) => line !== ""),
);
const routedKinds = computed(() =>
  draft.category === "unclassified" ? null : TARGET_KINDS[draft.category],
);

const runs = useLoader(() => listTestRuns(props.project));
const runOptions = computed(() =>
  (runs.data.value ?? []).map((item) => ({
    value: item.code,
    label: `${item.code} · ${item.build_ref ?? ""}`,
  })),
);

const errors = computed(() => {
  const required = (missing: boolean, text: string) => (attempted.value && missing ? text : null);
  return {
    title: required(draft.title.trim() === "", "请用一句话写明问题。"),
    build: required(draft.build === null, "请选择发现问题的构建。"),
    steps: required(steps.value.length === 0, "请写出能复现问题的步骤。"),
    expected: required(draft.expected.trim() === "", "请填写预期结果。"),
    actual: required(draft.actual.trim() === "", "请填写实际结果。"),
    evidence: required(draft.evidence.length === 0, "请上传至少一份证据，例如截图或日志。"),
    targets: required(
      routedKinds.value !== null && draft.targets.length === 0,
      "请选择需要修订的条目。",
    ),
  };
});

const categories = (Object.keys(CATEGORY) as FeedbackCategory[]).map((value) => ({
  value,
  label: value === "unclassified" ? "暂不判定" : CATEGORY[value],
}));
const setCategory = (): void => {
  draft.targets = [];
};

async function submit(): Promise<void> {
  attempted.value = true;
  const { build } = draft;
  if (build === null || Object.values(errors.value).some((error) => error !== null)) return;
  await run(async () => {
    const feedback = await submitFeedback({
      project: props.project,
      title: draft.title.trim(),
      build_ref: build,
      baseline_ref: draft.baselineBuild,
      baseline: draft.baseline,
      severity: draft.severity,
      category: draft.category,
      targets: draft.targets,
      repro_steps: steps.value,
      expected: draft.expected.trim(),
      actual: draft.actual.trim(),
      evidence_ids: draft.evidence,
      test_run: draft.run ?? null,
      test_case: draft.testCase[0] ?? null,
      idempotency_key: idempotencyKey,
    });
    saved.value = true;
    emit("saved", feedback);
  });
}
</script>

<template>
  <form
    class="feedback-form"
    novalidate
    @submit.prevent="submit"
  >
    <FormField
      v-slot="{ id }"
      label="问题"
      required
      :error="errors.title"
    >
      <Input
        :id="id"
        v-model:value="draft.title"
        :maxlength="300"
        placeholder="例如：Key 吊销后仍能保存 PRD"
      />
    </FormField>
    <div class="pair">
      <FormField
        v-slot="{ id }"
        label="构建"
        required
        :error="errors.build"
      >
        <BuildSelect
          :id="id"
          v-model="draft.build"
          :project="project"
          prefer="latest"
        />
      </FormField>
      <FormField
        v-slot="{ id }"
        label="对比基线"
      >
        <BuildSelect
          :id="id"
          v-model="draft.baselineBuild"
          :project="project"
          prefer="baseline"
        />
      </FormField>
      <FormField
        label="基线对比"
        group
        hint="在基线上也能复现的问题属于历史遗留。"
      >
        <RadioGroup
          v-model:value="draft.baseline"
          button-style="solid"
        >
          <RadioButton value="new">
            {{ BASELINE.new }}
          </RadioButton>
          <RadioButton value="pre_existing">
            {{ BASELINE.pre_existing }}
          </RadioButton>
        </RadioGroup>
      </FormField>
      <FormField
        label="严重度"
        group
      >
        <RadioGroup
          v-model:value="draft.severity"
          button-style="solid"
        >
          <RadioButton
            v-for="(item, value) in SEVERITY"
            :key="value"
            :value="value"
          >
            {{ item.label }}
          </RadioButton>
        </RadioGroup>
      </FormField>
    </div>
    <FormField
      v-slot="{ id }"
      label="复现步骤"
      required
      hint="每行一步。"
      :error="errors.steps"
    >
      <Textarea
        :id="id"
        v-model:value="draft.steps"
        :auto-size="{ minRows: 3, maxRows: 12 }"
      />
    </FormField>
    <div class="pair">
      <FormField
        v-slot="{ id }"
        label="预期"
        required
        :error="errors.expected"
      >
        <Textarea
          :id="id"
          v-model:value="draft.expected"
          :auto-size="{ minRows: 2, maxRows: 8 }"
        />
      </FormField>
      <FormField
        v-slot="{ id }"
        label="实际"
        required
        :error="errors.actual"
      >
        <Textarea
          :id="id"
          v-model:value="draft.actual"
          :auto-size="{ minRows: 2, maxRows: 8 }"
        />
      </FormField>
    </div>
    <FormField
      label="证据"
      required
      group
      :error="errors.evidence"
    >
      <EvidencePicker
        v-model="draft.evidence"
        :project="project"
        label="上传证据"
      />
    </FormField>
    <div class="pair">
      <FormField
        v-slot="{ id }"
        label="来自测试运行"
      >
        <Select
          :id="id"
          v-model:value="draft.run"
          :options="runOptions"
          :loading="runs.loading.value"
          placeholder="可选"
          show-search
          allow-clear
        />
      </FormField>
      <FormField
        v-slot="{ id }"
        label="相关用例"
      >
        <RefSelect
          :id="id"
          v-model="draft.testCase"
          :project="project"
          :kinds="['test_case']"
          placeholder="可选"
        />
      </FormField>
    </div>
    <FormField
      v-slot="{ id }"
      label="问题类别"
      hint="能确定时直接分流；不确定时先提交，之后再判定。"
    >
      <Select
        :id="id"
        v-model:value="draft.category"
        :options="categories"
        @change="setCategory"
      />
    </FormField>
    <FormField
      v-if="routedKinds !== null"
      v-slot="{ id }"
      label="需要修订的条目"
      required
      :error="errors.targets"
    >
      <RefSelect
        :id="id"
        v-model="draft.targets"
        :project="project"
        :kinds="routedKinds"
        multiple
      />
    </FormField>
    <div class="form-actions">
      <Button
        type="primary"
        html-type="submit"
        :loading="busy"
      >
        提交
      </Button>
      <Button @click="emit('cancel')">
        取消
      </Button>
    </div>
  </form>
</template>

<style scoped>
.feedback-form {
  display: grid;
  gap: var(--space-4);
}

.pair {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  align-items: start;
  gap: var(--space-4);
}
</style>
