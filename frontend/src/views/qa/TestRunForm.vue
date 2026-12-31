<script setup lang="ts">
import { Alert, Button, Input, RadioButton, RadioGroup } from "ant-design-vue";
import { computed, reactive, ref, watch } from "vue";
import { submitTestRun } from "../../api/qa";
import type { RunResult, TestRun } from "../../api/types";
import BuildSelect from "../../components/BuildSelect.vue";
import EvidencePicker from "../../components/EvidencePicker.vue";
import FormField from "../../components/FormField.vue";
import MarkdownEditor from "../../components/MarkdownEditor.vue";
import RefSelect from "../../components/RefSelect.vue";
import { useAction } from "../../composables/useAction";
import { useUnsavedGuard } from "../../composables/useDrawer";
import { submissionKey } from "../../lib/format";
import { statusOf } from "../../lib/labels";

interface CaseDraft {
  test_case: string;
  title: string;
  result: RunResult;
  note_md: string;
  evidence: string[];
}

const props = defineProps<{ project: string }>();
const emit = defineEmits<{ saved: [run: TestRun]; cancel: [] }>();
const { busy, run } = useAction();

const build = ref<string | null>(null);
const baseline = ref<string | null>(null);
const summary = ref("");
const evidence = ref<string[]>([]);
const chosen = ref<string[]>([]);
const cases = reactive(new Map<string, CaseDraft>());
const problems = ref<string[]>([]);
const saved = ref(false);
const idempotencyKey = submissionKey();

useUnsavedGuard(
  computed(
    () =>
      !saved.value &&
      (summary.value !== "" || evidence.value.length > 0 || chosen.value.length > 0),
  ),
);

/** Kept for cases taken out and put back, so their notes are not lost. */
const drafts = computed(() =>
  chosen.value.map((code) => cases.get(code)).filter((item) => item !== undefined),
);
function pickCases(rows: { code: string; title: string }[]): void {
  for (const { code, title } of rows) {
    if (!cases.has(code)) {
      cases.set(code, { test_case: code, title, result: "passed", note_md: "", evidence: [] });
    }
  }
}
const takenElsewhere = (own: string[]): string[] =>
  [...evidence.value, ...drafts.value.flatMap((item) => item.evidence)].filter(
    (code) => !own.includes(code),
  );

const RESULTS: RunResult[] = ["passed", "failed", "blocked"];

function findProblems(): string[] {
  const found: string[] = [];
  if (build.value === null) found.push("请选择被测构建。");
  if (evidence.value.length === 0) found.push("请上传至少一份本次运行的整体证据，例如完整日志。");
  if (drafts.value.length === 0) found.push("请选择至少一条运行过的用例。");
  for (const item of drafts.value) {
    if (item.result !== "passed" && item.evidence.length === 0) {
      found.push(`${item.test_case} ${statusOf(item.result).label}，请上传能证明该结果的证据。`);
    }
  }
  return found;
}
watch([build, evidence, drafts], () => {
  if (problems.value.length > 0) problems.value = findProblems();
}, { deep: true });

async function submit(): Promise<void> {
  problems.value = findProblems();
  const buildRef = build.value;
  if (problems.value.length > 0 || buildRef === null) return;
  await run(async () => {
    const submitted = await submitTestRun({
      project: props.project,
      build_ref: buildRef,
      baseline_ref: baseline.value,
      summary_md: summary.value,
      evidence_ids: evidence.value,
      results: drafts.value.map(({ test_case, result, note_md, evidence: files }) => ({
        test_case,
        result,
        note_md,
        evidence_ids: files,
      })),
      idempotency_key: idempotencyKey,
    });
    saved.value = true;
    emit("saved", submitted);
  });
}
</script>

<template>
  <form
    class="run-form"
    novalidate
    @submit.prevent="submit"
  >
    <div class="pair">
      <FormField
        v-slot="{ id }"
        label="被测构建"
        required
      >
        <BuildSelect
          :id="id"
          v-model="build"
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
          v-model="baseline"
          :project="project"
          prefer="baseline"
        />
      </FormField>
    </div>
    <FormField
      v-slot="{ id }"
      label="运行摘要"
    >
      <MarkdownEditor
        :id="id"
        v-model="summary"
        :rows="4"
      />
    </FormField>
    <FormField
      label="整体证据"
      required
      group
      hint="本次运行的完整日志、录屏或截图。没有真实运行证据的结果不会被接受。"
    >
      <EvidencePicker
        v-model="evidence"
        :project="project"
        label="上传整体证据"
        :taken="takenElsewhere(evidence)"
      />
    </FormField>
    <FormField
      v-slot="{ id }"
      label="运行过的用例"
      required
    >
      <RefSelect
        :id="id"
        v-model="chosen"
        :project="project"
        :kinds="['test_case']"
        multiple
        placeholder="选择用例"
        @pick="pickCases"
      />
    </FormField>
    <ul
      v-if="drafts.length > 0"
      class="cases"
    >
      <li
        v-for="item in drafts"
        :key="item.test_case"
        role="group"
        :aria-label="item.test_case"
      >
        <div class="head">
          <span class="title"><span class="tabular">{{ item.test_case }}</span> {{ item.title }}</span>
          <RadioGroup
            v-model:value="item.result"
            size="small"
            :aria-label="`${item.test_case} 的结果`"
          >
            <RadioButton
              v-for="result in RESULTS"
              :key="result"
              :value="result"
            >
              {{ statusOf(result).label }}
            </RadioButton>
          </RadioGroup>
        </div>
        <Input
          v-model:value="item.note_md"
          :aria-label="`${item.test_case} 的说明`"
          placeholder="实际看到了什么（可选）"
        />
        <EvidencePicker
          v-model="item.evidence"
          :project="project"
          :label="`上传 ${item.test_case} 证据`"
          :taken="takenElsewhere(item.evidence)"
        />
      </li>
    </ul>
    <Alert
      v-if="problems.length > 0"
      type="error"
      show-icon
      role="alert"
      message="还不能提交"
    >
      <template #description>
        <ul>
          <li
            v-for="problem in problems"
            :key="problem"
          >
            {{ problem }}
          </li>
        </ul>
      </template>
    </Alert>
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
.run-form {
  display: grid;
  gap: var(--space-4);
}

.pair {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: var(--space-4);
}

.cases li {
  display: grid;
  gap: var(--space-2);
  padding: var(--space-3) 0;
  border-top: 1px solid var(--color-border);
}

.cases li:last-child {
  border-bottom: 1px solid var(--color-border);
}

.head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
}

.title {
  font-weight: 600;
}
</style>
