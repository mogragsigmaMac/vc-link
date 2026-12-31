<script setup lang="ts">
import { PlusOutlined } from "@ant-design/icons-vue";
import { Button } from "ant-design-vue";
import { computed } from "vue";
import { RouterLink } from "vue-router";
import { listBuilds, registerBuild } from "../../api/artifacts";
import type { Build } from "../../api/types";
import DataTable, { type Column } from "../../components/DataTable.vue";
import DetailDrawer from "../../components/DetailDrawer.vue";
import DetailSection from "../../components/DetailSection.vue";
import EmptyState from "../../components/EmptyState.vue";
import FactList from "../../components/FactList.vue";
import MarkdownViewer from "../../components/MarkdownViewer.vue";
import PageHeader from "../../components/PageHeader.vue";
import StatusTag from "../../components/StatusTag.vue";
import WorkPage from "../../components/WorkPage.vue";
import { useAction } from "../../composables/useAction";
import { useDrawer } from "../../composables/useDrawer";
import { useLoader } from "../../composables/useLoader";
import { formatTime } from "../../lib/format";
import { canWrite } from "../../lib/permissions";
import { toast } from "../../lib/toast";
import { isActive } from "../../state/project";
import { role } from "../../state/session";
import BuildForm from "./BuildForm.vue";

const props = defineProps<{ project: string }>();
const writable = computed(() => canWrite(role.value, "build") && isActive(props.project));
const drawer = useDrawer();
const { busy, run } = useAction();
const builds = useLoader(() => listBuilds(props.project));
const open = computed(
  () => builds.data.value?.find((build) => build.build_ref === drawer.openCode.value) ?? null,
);

const columns: Column<Build>[] = [
  { key: "build_ref", title: "构建" },
  { key: "baseline", title: "基线", width: 92 },
  { key: "env_url", title: "测试环境", width: 240, secondary: true },
  { key: "by", title: "登记人", width: 110, secondary: true },
  {
    key: "created_at",
    title: "登记时间",
    width: 150,
    compare: (a, b) => a.created_at.localeCompare(b.created_at),
  },
];

const isWebUrl = (url: string | null): url is string => url !== null && /^https?:\/\//i.test(url);

const makeBaseline = (build: Build) =>
  run(async () => {
    await registerBuild(props.project, {
      build_ref: build.build_ref,
      env_url: build.env_url,
      notes_md: build.notes_md,
      baseline: true,
    });
    toast.success(`${build.build_ref} 已设为基线`);
    await builds.reload();
  });

async function registered(buildRef: string): Promise<void> {
  toast.success(`已登记 ${buildRef}`);
  void builds.reload();
  await drawer.open(buildRef);
}
</script>

<template>
  <WorkPage>
    <PageHeader
      title="Build 基线"
      description="测试在哪个构建上进行，以及用哪个稳定构建作对比。一个项目只有一个基线。"
    >
      <template #actions>
        <Button
          v-if="writable"
          type="primary"
          @click="drawer.create()"
        >
          <template #icon>
            <PlusOutlined aria-hidden="true" />
          </template>
          登记构建
        </Button>
      </template>
    </PageHeader>
    <DataTable
      label="构建"
      :columns="columns"
      :rows="builds.data.value"
      :row-key="(row) => row.build_ref"
      :error="builds.error.value"
      :retry="builds.reload"
      :selected="drawer.openCode.value"
      :compact="drawer.isOpen.value"
      :open-row="(row) => drawer.open(row.build_ref)"
    >
      <template #cell-build_ref="{ row }">
        <RouterLink
          class="mono"
          :to="{ query: { ref: row.build_ref } }"
        >
          {{ row.build_ref }}
        </RouterLink>
      </template>
      <template #cell-baseline="{ row }">
        <StatusTag
          v-if="row.is_baseline"
          tone="info"
          label="当前基线"
        />
      </template>
      <template #cell-env_url="{ row }">
        <a
          v-if="isWebUrl(row.env_url)"
          :href="row.env_url"
          target="_blank"
          rel="noopener noreferrer"
        >{{ row.env_url }}</a>
        <span
          v-else
          class="muted"
        >{{ row.env_url ?? "未填写" }}</span>
      </template>
      <template #cell-by="{ row }">
        {{ row.registered_by_name ?? "未知" }}
      </template>
      <template #cell-created_at="{ row }">
        <time
          class="tabular"
          :datetime="row.created_at"
        >{{ formatTime(row.created_at) }}</time>
      </template>
      <template #empty>
        <EmptyState
          title="还没有构建"
          description="研发登记可测构建后，测试才能提交测试运行和反馈。"
        >
          <Button
            v-if="writable"
            @click="drawer.create()"
          >
            登记构建
          </Button>
        </EmptyState>
      </template>
    </DataTable>
    <template #drawer>
      <DetailDrawer
        v-if="drawer.creating.value"
        title="登记构建"
        @close="drawer.close"
      >
        <BuildForm
          :project="project"
          @saved="registered"
          @cancel="drawer.close"
        />
      </DetailDrawer>
      <DetailDrawer
        v-else-if="drawer.openCode.value !== null"
        :title="drawer.openCode.value"
        :loading="builds.data.value === null"
        @close="drawer.close"
      >
        <template
          v-if="open?.is_baseline"
          #tags
        >
          <StatusTag
            tone="info"
            label="当前基线"
          />
        </template>
        <template
          v-if="open !== null && writable && !open.is_baseline"
          #actions
        >
          <Button
            size="small"
            :loading="busy"
            @click="makeBaseline(open)"
          >
            设为基线
          </Button>
        </template>
        <template v-if="open !== null">
          <FactList
            :facts="[
              { label: '登记人', value: open.registered_by_name ?? '未知' },
              { label: '登记时间', value: formatTime(open.created_at) },
              { label: '测试环境', value: open.env_url ?? '未填写' },
            ]"
          />
          <DetailSection title="构建说明">
            <MarkdownViewer :source="open.notes_md" />
          </DetailSection>
        </template>
        <EmptyState
          v-else
          title="没有找到这个构建"
          description="它可能属于另一个项目。"
        />
      </DetailDrawer>
    </template>
  </WorkPage>
</template>
