<script setup lang="ts">
import { Button } from "ant-design-vue";
import { RouterLink, useRouter } from "vue-router";
import { getTestRun } from "../../api/qa";
import type { TestRun } from "../../api/types";
import DetailDrawer from "../../components/DetailDrawer.vue";
import DetailSection from "../../components/DetailSection.vue";
import EvidenceList from "../../components/EvidenceList.vue";
import FactList from "../../components/FactList.vue";
import MarkdownViewer from "../../components/MarkdownViewer.vue";
import StatusTag from "../../components/StatusTag.vue";
import { useLoader } from "../../composables/useLoader";
import { formatTime } from "../../lib/format";
import { statusOf } from "../../lib/labels";
import { itemRoute } from "../../lib/routes";

const props = defineProps<{ project: string; code: string; writable: boolean }>();
const emit = defineEmits<{ close: [] }>();
const router = useRouter();
const run = useLoader(() => getTestRun(props.project, props.code));

const report = (current: TestRun, testCase: string) =>
  router.push({
    name: "feedback",
    params: { project: props.project },
    query: {
      new: "1",
      run: current.code,
      case: testCase,
      ...(current.build_ref === null ? {} : { build: current.build_ref }),
    },
  });
</script>

<template>
  <DetailDrawer
    :code="run.data.value?.code"
    :title="run.data.value ? '测试运行报告' : code"
    wide
    :loading="run.data.value === null"
    :error="run.data.value === null ? run.error.value : null"
    :retry="run.reload"
    @close="emit('close')"
  >
    <template v-if="run.data.value !== null">
      <FactList
        :facts="[
          { label: '构建', value: run.data.value.build_ref ?? '未知', mono: true },
          { label: '对比基线', value: run.data.value.baseline_ref ?? '没有基线', mono: true },
          { label: '提交人', value: run.data.value.submitted_by ?? '未知' },
          { label: '提交时间', value: formatTime(run.data.value.created_at) },
        ]"
      />
      <DetailSection title="运行摘要">
        <MarkdownViewer
          :source="run.data.value.summary_md"
          empty="没有填写摘要。"
        />
      </DetailSection>
      <DetailSection title="用例结果">
        <ul class="results">
          <li
            v-for="result in run.data.value.results"
            :key="result.test_case"
          >
            <div class="head">
              <StatusTag v-bind="statusOf(result.result)" />
              <RouterLink
                class="tabular"
                :to="itemRoute(project, 'test_case', result.test_case)"
              >
                {{ result.test_case }}
              </RouterLink>
              <span class="title">{{ result.title }}</span>
              <Button
                v-if="writable && result.result !== 'passed'"
                size="small"
                @click="report(run.data.value, result.test_case)"
              >
                提交反馈
              </Button>
            </div>
            <MarkdownViewer
              v-if="result.note_md"
              :source="result.note_md"
            />
            <EvidenceList
              v-if="result.evidence.length > 0"
              :project="project"
              :evidence="result.evidence"
            />
          </li>
        </ul>
      </DetailSection>
      <DetailSection title="运行证据">
        <EvidenceList
          :project="project"
          :evidence="run.data.value.evidence"
        />
      </DetailSection>
      <DetailSection
        v-if="run.data.value.feedback.length > 0"
        title="产生的反馈"
      >
        <ul class="results">
          <li
            v-for="item in run.data.value.feedback"
            :key="item.code"
          >
            <div class="head">
              <RouterLink
                class="tabular"
                :to="itemRoute(project, 'test_feedback', item.code)"
              >
                {{ item.code }}
              </RouterLink>
              <span class="title">{{ item.title }}</span>
              <StatusTag v-bind="statusOf(item.status)" />
            </div>
          </li>
        </ul>
      </DetailSection>
    </template>
  </DetailDrawer>
</template>

<style scoped>
.results li {
  display: grid;
  gap: var(--space-2);
  padding: var(--space-3) 0;
  border-top: 1px solid var(--color-border);
}

.results li:last-child {
  border-bottom: 1px solid var(--color-border);
}

.head {
  display: flex;
  align-items: center;
  gap: var(--space-3);
}

.title {
  flex: 1;
  min-width: 0;
}
</style>
