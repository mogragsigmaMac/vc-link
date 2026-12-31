<script setup lang="ts">
import { DiffOutlined, DownOutlined, EditOutlined } from "@ant-design/icons-vue";
import { Button, Dropdown, Menu, MenuItem } from "ant-design-vue";
import { computed, ref } from "vue";
import { getArtifact, getLineage, saveArtifact } from "../../api/artifacts";
import { ApiError } from "../../api/client";
import { listImpactFlags } from "../../api/qa";
import type { Artifact, ArtifactKind } from "../../api/types";
import DetailDrawer from "../../components/DetailDrawer.vue";
import DetailSection from "../../components/DetailSection.vue";
import FactList from "../../components/FactList.vue";
import ImpactFlagList from "../../components/ImpactFlagList.vue";
import MarkdownViewer from "../../components/MarkdownViewer.vue";
import RevisionDiffModal from "../../components/RevisionDiffModal.vue";
import StatusTag from "../../components/StatusTag.vue";
import TraceabilityBar from "../../components/TraceabilityBar.vue";
import { useAction } from "../../composables/useAction";
import { useLoader } from "../../composables/useLoader";
import { KIND, STATUSES, statusOf } from "../../lib/labels";
import { toast } from "../../lib/toast";
import { isActive } from "../../state/project";
import ArtifactForm from "./ArtifactForm.vue";
import { artifactFacts, MODULES } from "./modules";
import PrdUiSpecs from "./PrdUiSpecs.vue";
import UiSpecImages from "./UiSpecImages.vue";

const props = defineProps<{
  project: string;
  kind: ArtifactKind;
  code: string;
  writable: boolean;
}>();
const emit = defineEmits<{ close: []; changed: [] }>();
const { busy, run } = useAction();

const detail = useLoader(async () => {
  const [artifact, lineage, flags] = await Promise.all([
    getArtifact(props.project, props.code, props.kind),
    getLineage(props.project, props.code, props.kind),
    listImpactFlags(props.project, false),
  ]);
  return {
    artifact,
    lineage,
    flags: flags.filter((flag) => flag.entity.code === artifact.code),
  };
});
const artifact = computed(() => detail.data.value?.artifact ?? null);
const editing = ref(false);
const comparing = ref(false);

function refresh(): void {
  void detail.reload();
  emit("changed");
}

function saved(next: Artifact): void {
  editing.value = false;
  toast.success(`已保存 ${next.code} v${next.version}`);
  refresh();
}

const setStatus = (status: string) =>
  run(
    async () => {
      const current = artifact.value;
      if (current === null) return;
      const next = await saveArtifact(props.kind, {
        project: props.project,
        ref: current.code,
        expected_version: current.version,
        status,
        change_note: `状态改为${statusOf(status).label}`,
      });
      toast.success(`${next.code} 已改为${statusOf(next.status).label}`);
      refresh();
    },
    (error) => {
      if (!(error instanceof ApiError) || error.code !== "VERSION_CONFLICT") return false;
      toast.error("条目刚被他人更新，已载入最新版本，请确认后重试。");
      refresh();
      return true;
    },
  );
</script>

<template>
  <DetailDrawer
    :code="artifact?.code ?? code"
    :title="artifact?.title ?? KIND[kind]"
    :loading="artifact === null"
    :error="artifact === null ? detail.error.value : null"
    :retry="detail.reload"
    @close="emit('close')"
  >
    <template
      v-if="artifact !== null"
      #tags
    >
      <StatusTag v-bind="statusOf(artifact.status)" />
    </template>
    <template
      v-if="artifact !== null && !editing"
      #actions
    >
      <template v-if="writable">
        <Button
          size="small"
          @click="editing = true"
        >
          <template #icon>
            <EditOutlined aria-hidden="true" />
          </template>
          编辑
        </Button>
        <Dropdown :trigger="['click']">
          <Button
            size="small"
            :loading="busy"
          >
            更改状态 <DownOutlined aria-hidden="true" />
          </Button>
          <template #overlay>
            <Menu @click="({ key }) => setStatus(String(key))">
              <MenuItem
                v-for="status in STATUSES[kind].filter((item) => item !== artifact?.status)"
                :key="status"
              >
                {{ statusOf(status).label }}
              </MenuItem>
            </Menu>
          </template>
        </Dropdown>
      </template>
      <Button
        size="small"
        @click="comparing = true"
      >
        <template #icon>
          <DiffOutlined aria-hidden="true" />
        </template>
        版本差异
      </Button>
    </template>

    <ArtifactForm
      v-if="editing && artifact !== null"
      :project="project"
      :kind="kind"
      :artifact="artifact"
      @saved="saved"
      @cancel="editing = false"
    />
    <template v-else-if="artifact !== null && detail.data.value !== null">
      <TraceabilityBar
        :project="project"
        :lineage="detail.data.value.lineage"
        :editable="isActive(project)"
        @changed="refresh"
      />
      <DetailSection
        v-if="detail.data.value.flags.length > 0"
        title="影响标记"
      >
        <ImpactFlagList
          :project="project"
          :flags="detail.data.value.flags"
          @changed="refresh"
        />
      </DetailSection>
      <FactList :facts="artifactFacts(project, artifact)" />
      <DetailSection :title="MODULES[kind].bodyTitle">
        <MarkdownViewer :source="artifact.body_md" />
      </DetailSection>
      <template v-if="artifact.kind === 'prd_item'">
        <DetailSection title="验收标准">
          <MarkdownViewer
            :source="artifact.acceptance_md"
            empty="还没有写验收标准。"
          />
        </DetailSection>
        <PrdUiSpecs
          :project="project"
          :prd="artifact.code"
          :writable="writable"
        />
      </template>
      <UiSpecImages
        v-else-if="artifact.kind === 'ui_spec'"
        :project="project"
        :code="artifact.code"
        :writable="writable"
      />
      <template v-else-if="artifact.kind === 'test_case'">
        <DetailSection title="步骤">
          <MarkdownViewer :source="artifact.steps_md" />
        </DetailSection>
        <DetailSection title="预期结果">
          <MarkdownViewer :source="artifact.expected_md" />
        </DetailSection>
      </template>
    </template>
    <RevisionDiffModal
      v-if="comparing"
      :project="project"
      :kind="kind"
      :code="code"
      @close="comparing = false"
    />
  </DetailDrawer>
</template>
