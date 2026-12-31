<script setup lang="ts">
import { Button } from "ant-design-vue";
import { ref } from "vue";
import { RouterLink } from "vue-router";
import type { ImpactFlag } from "../api/types";
import { impactOutcome, impactReason } from "../lib/impact";
import { ROLE } from "../lib/labels";
import { canAcknowledge } from "../lib/permissions";
import { codeRoute } from "../lib/routes";
import { isActive } from "../state/project";
import { role } from "../state/session";
import AckImpactModal from "./AckImpactModal.vue";
import RevisionDiffModal from "./RevisionDiffModal.vue";
import StatusTag from "./StatusTag.vue";

defineProps<{ project: string; flags: readonly ImpactFlag[] }>();
const emit = defineEmits<{ changed: [] }>();
const acknowledging = ref<ImpactFlag | null>(null);
const comparing = ref<ImpactFlag | null>(null);

function acknowledged(): void {
  acknowledging.value = null;
  emit("changed");
}
</script>

<template>
  <ul class="impact-flags">
    <li
      v-for="flag in flags"
      :key="flag.id"
    >
      <div class="head">
        <RouterLink
          class="tabular"
          :to="codeRoute(project, flag.code) ?? ''"
        >
          {{ flag.code }}
        </RouterLink>
        <RouterLink
          class="entity"
          :to="codeRoute(project, flag.entity.code) ?? ''"
        >
          {{ flag.entity.code }} {{ flag.entity.title }}
        </RouterLink>
        <StatusTag
          :tone="flag.acknowledged ? 'neutral' : 'warning'"
          :label="flag.acknowledged ? '已确认' : `待${ROLE[flag.owner_role]}确认`"
        />
      </div>
      <p class="muted">
        {{ impactReason(flag) }}
      </p>
      <p v-if="flag.acknowledged">
        {{ impactOutcome(flag) }}
      </p>
      <div
        v-else
        class="form-actions"
      >
        <Button
          v-if="canAcknowledge(role, flag) && isActive(project)"
          size="small"
          :aria-label="`确认 ${flag.code}`"
          @click="acknowledging = flag"
        >
          确认影响
        </Button>
        <Button
          v-if="flag.source.from_version && flag.source.to_version"
          size="small"
          @click="comparing = flag"
        >
          查看改动
        </Button>
      </div>
    </li>
  </ul>
  <AckImpactModal
    v-if="acknowledging !== null"
    :project="project"
    :flag="acknowledging"
    @close="acknowledging = null"
    @acknowledged="acknowledged"
  />
  <RevisionDiffModal
    v-if="comparing !== null && comparing.source.from_version && comparing.source.to_version"
    :project="project"
    :kind="comparing.source.code.startsWith('UIS') ? 'ui_spec' : 'prd_item'"
    :code="comparing.source.code"
    :range="{ from: comparing.source.from_version, to: comparing.source.to_version }"
    @close="comparing = null"
  />
</template>

<style scoped>
li {
  display: grid;
  gap: var(--space-1);
  padding: var(--space-3) 0;
  border-top: 1px solid var(--color-border);
}

li:last-child {
  border-bottom: 1px solid var(--color-border);
}

.head {
  display: flex;
  align-items: center;
  gap: var(--space-3);
}

.entity {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  color: var(--color-text);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.form-actions {
  margin-top: var(--space-1);
}
</style>
