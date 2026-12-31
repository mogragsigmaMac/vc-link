<script setup lang="ts">
import { computed } from "vue";
import { RouterLink } from "vue-router";
import { getFeedback } from "../../api/qa";
import DetailDrawer from "../../components/DetailDrawer.vue";
import DetailSection from "../../components/DetailSection.vue";
import EvidenceList from "../../components/EvidenceList.vue";
import FactList from "../../components/FactList.vue";
import ImpactFlagList from "../../components/ImpactFlagList.vue";
import StatusTag from "../../components/StatusTag.vue";
import { useLoader } from "../../composables/useLoader";
import { formatTime } from "../../lib/format";
import { BASELINE, CATEGORY, SEVERITY, statusOf } from "../../lib/labels";
import { codeRoute } from "../../lib/routes";
import FeedbackActions from "./FeedbackActions.vue";

const props = defineProps<{ project: string; code: string }>();
const emit = defineEmits<{ close: []; changed: [] }>();
const detail = useLoader(() => getFeedback(props.project, props.code));
const feedback = computed(() => detail.data.value);

const sources = computed(() =>
  [feedback.value?.test_run, feedback.value?.test_case].filter((code) => code != null),
);

function changed(): void {
  void detail.reload();
  emit("changed");
}
</script>

<template>
  <DetailDrawer
    :code="feedback?.code"
    :title="feedback?.title ?? code"
    wide
    :loading="feedback === null"
    :error="feedback === null ? detail.error.value : null"
    :retry="detail.reload"
    @close="emit('close')"
  >
    <template
      v-if="feedback !== null"
      #tags
    >
      <StatusTag
        :tone="feedback.baseline === 'new' ? 'info' : 'neutral'"
        :label="BASELINE[feedback.baseline]"
      />
      <StatusTag
        :tone="SEVERITY[feedback.severity].tone"
        :label="`严重度${SEVERITY[feedback.severity].label}`"
      />
      <StatusTag v-bind="statusOf(feedback.status)" />
    </template>
    <template v-if="feedback !== null">
      <p v-if="feedback.duplicate_of">
        与
        <RouterLink :to="codeRoute(project, feedback.duplicate_of) ?? ''">
          {{ feedback.duplicate_of }}
        </RouterLink>
        重复，已关闭。
      </p>
      <p v-if="feedback.reject_reason">
        已驳回：{{ feedback.reject_reason }}
      </p>
      <DetailSection title="运行证据">
        <div class="evidence">
          <FactList
            :facts="[
              { label: '构建', value: feedback.build_ref ?? '未知', mono: true },
              { label: '基线', value: feedback.baseline_ref ?? '没有基线', mono: true },
              ...(feedback.verify_build_ref
                ? [{ label: '复验构建', value: feedback.verify_build_ref, mono: true }]
                : []),
              { label: '提交', value: `${feedback.submitted_by ?? '未知'} · ${formatTime(feedback.created_at)}` },
              { label: '类别', value: CATEGORY[feedback.category] },
            ]"
          />
          <div>
            <h4>复现步骤</h4>
            <ol class="steps">
              <li
                v-for="(step, index) in feedback.repro_steps"
                :key="index"
              >
                {{ step }}
              </li>
            </ol>
          </div>
          <div class="outcomes">
            <div>
              <h4>预期</h4>
              <p>{{ feedback.expected }}</p>
            </div>
            <div>
              <h4>实际</h4>
              <p>{{ feedback.actual }}</p>
            </div>
          </div>
          <EvidenceList
            :project="project"
            :evidence="feedback.evidence"
          />
        </div>
      </DetailSection>
      <FeedbackActions
        :project="project"
        :feedback="feedback"
        @changed="changed"
      />
      <DetailSection
        v-if="feedback.targets.length > 0"
        title="需要修订的条目"
      >
        <ul class="rows">
          <li
            v-for="target in feedback.targets"
            :key="target.code"
          >
            <RouterLink
              class="tabular"
              :to="codeRoute(project, target.code) ?? ''"
            >
              {{ target.code }}
            </RouterLink>
            <span class="title">{{ target.title }}</span>
            <span class="muted tabular">分流时 v{{ target.routed_version }}，现在 v{{ target.version }}</span>
            <StatusTag v-bind="statusOf(target.status)" />
          </li>
        </ul>
      </DetailSection>
      <DetailSection
        v-if="feedback.impact_flags.length > 0"
        title="影响标记"
      >
        <ImpactFlagList
          :project="project"
          :flags="feedback.impact_flags"
          @changed="changed"
        />
      </DetailSection>
      <DetailSection
        v-if="feedback.tasks.length > 0"
        title="修复任务"
      >
        <ul class="rows">
          <li
            v-for="task in feedback.tasks"
            :key="task.code"
          >
            <RouterLink
              class="tabular"
              :to="codeRoute(project, task.code) ?? ''"
            >
              {{ task.code }}
            </RouterLink>
            <span class="title">{{ task.title }}</span>
            <span class="muted">{{ task.assignee ?? "未指派" }}</span>
            <StatusTag v-bind="statusOf(task.status)" />
          </li>
        </ul>
      </DetailSection>
      <p
        v-if="sources.length > 0"
        class="sources"
      >
        <span class="muted">来自</span>
        <RouterLink
          v-for="source in sources"
          :key="source"
          class="tabular"
          :to="codeRoute(project, source) ?? ''"
        >
          {{ source }}
        </RouterLink>
      </p>
    </template>
  </DetailDrawer>
</template>

<style scoped>
.evidence {
  display: grid;
  gap: var(--space-4);
}

h4 {
  margin-bottom: var(--space-1);
  font-size: var(--font-sm);
  font-weight: 600;
}

.steps {
  padding-left: var(--space-5);
  list-style: decimal;
}

.outcomes {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: var(--space-5);
}

.outcomes p {
  overflow-wrap: anywhere;
  white-space: pre-wrap;
}

.rows li {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  min-height: 40px;
  border-top: 1px solid var(--color-border);
}

.rows li:last-child {
  border-bottom: 1px solid var(--color-border);
}

.title {
  flex: 1;
  min-width: 0;
}

.sources {
  display: flex;
  gap: var(--space-3);
}
</style>
