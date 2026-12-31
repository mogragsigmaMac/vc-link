<script setup lang="ts">
import { PlusOutlined, RightOutlined } from "@ant-design/icons-vue";
import { Button } from "ant-design-vue";
import { ref } from "vue";
import { RouterLink, useRouter } from "vue-router";
import { getArtifact, listArtifacts } from "../../api/artifacts";
import DetailSection from "../../components/DetailSection.vue";
import ErrorNotice from "../../components/ErrorNotice.vue";
import MarkdownViewer from "../../components/MarkdownViewer.vue";
import StatusTag from "../../components/StatusTag.vue";
import { useAction } from "../../composables/useAction";
import { useLoader } from "../../composables/useLoader";
import { statusOf } from "../../lib/labels";
import { itemRoute } from "../../lib/routes";
import UiSpecImages from "./UiSpecImages.vue";

const props = defineProps<{ project: string; prd: string; writable: boolean }>();
const router = useRouter();
const { run } = useAction();
const specs = useLoader(async () =>
  (await listArtifacts(props.project, "ui_spec")).filter((row) => row.prd === props.prd),
);
const expanded = ref<string | null>(null);
const bodies = ref(new Map<string, string>());

async function toggle(code: string): Promise<void> {
  if (expanded.value === code) {
    expanded.value = null;
    return;
  }
  await run(async () => {
    if (!bodies.value.has(code)) {
      const spec = await getArtifact(props.project, code, "ui_spec");
      bodies.value.set(code, spec.body_md);
    }
    expanded.value = code;
  });
}

const create = () =>
  router.push({
    name: "ui-specs",
    params: { project: props.project },
    query: { new: "1", prd: props.prd },
  });
</script>

<template>
  <DetailSection title="UI 规范">
    <template #action>
      <Button
        v-if="writable"
        type="link"
        size="small"
        @click="create"
      >
        <template #icon>
          <PlusOutlined aria-hidden="true" />
        </template>
        新建 UI 规范
      </Button>
    </template>
    <ErrorNotice
      v-if="specs.error.value"
      :error="specs.error.value"
      :retry="specs.reload"
    />
    <p
      v-else-if="specs.data.value?.length === 0"
      class="muted"
    >
      这条 PRD 还没有 UI 规范。
    </p>
    <ul v-else>
      <li
        v-for="spec in specs.data.value ?? []"
        :key="spec.code"
      >
        <div class="row">
          <button
            type="button"
            class="toggle"
            :aria-expanded="expanded === spec.code"
            :aria-label="`${expanded === spec.code ? '收起' : '展开'} ${spec.code}`"
            @click="toggle(spec.code)"
          >
            <RightOutlined
              :rotate="expanded === spec.code ? 90 : 0"
              aria-hidden="true"
            />
          </button>
          <RouterLink
            class="tabular"
            :to="itemRoute(project, 'ui_spec', spec.code)"
          >
            {{ spec.code }}
          </RouterLink>
          <span class="title">{{ spec.title }}</span>
          <StatusTag v-bind="statusOf(spec.status)" />
        </div>
        <div
          v-if="expanded === spec.code"
          class="content"
        >
          <MarkdownViewer :source="bodies.get(spec.code) ?? ''" />
          <UiSpecImages
            :project="project"
            :code="spec.code"
            :writable="false"
          />
        </div>
      </li>
    </ul>
  </DetailSection>
</template>

<style scoped>
li {
  border-top: 1px solid var(--color-border);
}

li:last-child {
  border-bottom: 1px solid var(--color-border);
}

.row {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  min-height: 40px;
}

.toggle {
  width: 24px;
  height: 24px;
  padding: 0;
  border: 0;
  border-radius: var(--space-1);
  background: none;
  color: var(--color-text-secondary);
  font-size: var(--font-xs);
  cursor: pointer;
}

.toggle:hover {
  background: var(--color-canvas);
}

.title {
  flex: 1;
  min-width: 0;
}

.content {
  display: grid;
  gap: var(--space-4);
  padding: 0 0 var(--space-4) var(--space-8);
}
</style>
