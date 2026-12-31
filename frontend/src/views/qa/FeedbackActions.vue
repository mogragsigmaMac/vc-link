<script setup lang="ts">
import { Button } from "ant-design-vue";
import { computed, nextTick, ref, useTemplateRef } from "vue";
import { ApiError } from "../../api/client";
import {
  resolveFeedback,
  routeFeedback,
  triageFeedback,
  verifyFeedback,
  type TriageDecision,
} from "../../api/qa";
import type { Feedback, RoutedCategory, UnmetCondition, VerifyResult } from "../../api/types";
import DetailSection from "../../components/DetailSection.vue";
import GateNotice from "../../components/GateNotice.vue";
import { useAction } from "../../composables/useAction";
import { ROLE, statusOf } from "../../lib/labels";
import { canHandle } from "../../lib/permissions";
import { toast } from "../../lib/toast";
import { isActive } from "../../state/project";
import { role } from "../../state/session";
import CloseForm from "./CloseForm.vue";
import RouteForm from "./RouteForm.vue";
import VerifyForm from "./VerifyForm.vue";

const props = defineProps<{ project: string; feedback: Feedback }>();
const emit = defineEmits<{ changed: [] }>();
const { busy, run } = useAction();

type Mode = "next" | "recategorize" | "duplicate" | "rejected";
const mode = ref<Mode>("next");
const unmet = ref<UnmetCondition[]>([]);
const notice = useTemplateRef<HTMLDivElement>("notice");

const TITLE = { route: "分流", resolve: "修复", verify: "复验" };
const WAITING = {
  route: "判断问题类别并分流",
  resolve: "修复并满足下游门槛",
  verify: "在新构建上复验",
};
const mine = computed(() => canHandle(role.value, props.feedback) && isActive(props.project));
/** A fixed item only needs verification, so it can no longer be re-categorized or closed. */
const triageable = computed(() => props.feedback.next_action !== "verify");

const act = (work: () => Promise<Feedback>, onError?: (error: unknown) => boolean) =>
  run(async () => {
    const next = await work();
    mode.value = "next";
    unmet.value = [];
    toast.success(`${next.code} ${statusOf(next.status).label}`);
    emit("changed");
  }, onError);

const route = (category: RoutedCategory, targets: string[]) =>
  act(() => routeFeedback(props.project, props.feedback.code, category, targets));
const triage = (decision: TriageDecision) =>
  act(() => triageFeedback(props.project, props.feedback.code, decision));
const verify = (verification: { result: VerifyResult; build_ref: string; evidence_ids: string[] }) =>
  act(() => verifyFeedback(props.project, props.feedback.code, verification));
const resolve = () =>
  act(
    () => resolveFeedback(props.project, props.feedback.code),
    (error) => {
      if (!(error instanceof ApiError) || error.code !== "GATE_NOT_SATISFIED") return false;
      unmet.value = error.body?.unmet ?? [];
      void nextTick(() => notice.value?.scrollIntoView({ block: "nearest" }));
      return true;
    },
  );
</script>

<template>
  <DetailSection
    v-if="feedback.next_action !== null"
    :title="TITLE[feedback.next_action]"
  >
    <p
      v-if="!mine"
      class="muted"
    >
      等待{{ feedback.handler_role ? ROLE[feedback.handler_role] : "处理人" }}{{ WAITING[feedback.next_action] }}。
    </p>
    <template v-else>
      <RouteForm
        v-if="mode === 'recategorize'"
        :project="project"
        :busy="busy"
        cancellable
        @submit="(category, targets) => triage({ category, targets })"
        @cancel="mode = 'next'"
      />
      <CloseForm
        v-else-if="mode === 'duplicate' || mode === 'rejected'"
        :key="mode"
        :project="project"
        :code="feedback.code"
        :as="mode"
        :busy="busy"
        @submit="triage"
        @cancel="mode = 'next'"
      />
      <RouteForm
        v-else-if="feedback.next_action === 'route'"
        :project="project"
        :busy="busy"
        :cancellable="false"
        @submit="route"
      />
      <VerifyForm
        v-else-if="feedback.next_action === 'verify'"
        :project="project"
        :busy="busy"
        @submit="verify"
      />
      <div
        v-else
        class="resolve"
      >
        <div
          v-if="unmet.length > 0"
          ref="notice"
        >
          <GateNotice
            :project="project"
            :unmet="unmet"
          />
        </div>
        <p class="muted">
          {{
            feedback.category === "prd_design"
              ? "目标修订并回到就绪、影响标记全部确认、关联任务全部完成后，才能标记为已修复。"
              : "修复任务完成后，才能标记为已修复。"
          }}
        </p>
        <div class="form-actions">
          <Button
            type="primary"
            :loading="busy"
            @click="resolve"
          >
            标记为已修复
          </Button>
        </div>
      </div>
      <p
        v-if="mode === 'next' && triageable"
        class="others"
      >
        <span class="muted">处理不对？</span>
        <button
          v-if="feedback.next_action === 'resolve'"
          type="button"
          class="plain-button"
          @click="mode = 'recategorize'"
        >
          改判类别
        </button>
        <button
          type="button"
          class="plain-button"
          @click="mode = 'duplicate'"
        >
          标为重复
        </button>
        <button
          type="button"
          class="plain-button"
          @click="mode = 'rejected'"
        >
          驳回
        </button>
      </p>
    </template>
  </DetailSection>
</template>

<style scoped>
.resolve {
  display: grid;
  gap: var(--space-3);
}

.others {
  display: flex;
  gap: var(--space-4);
  margin-top: var(--space-3);
  font-size: var(--font-sm);
}
</style>
