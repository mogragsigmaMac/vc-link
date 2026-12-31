<script setup lang="ts">
import { PlusOutlined } from "@ant-design/icons-vue";
import { Alert, Button, Modal } from "ant-design-vue";
import { computed, ref } from "vue";
import { RouterLink } from "vue-router";
import { listKeys, listUsers, revokeKey } from "../../api/admin";
import { ApiError } from "../../api/client";
import type { ApiKey, IssuedKey } from "../../api/types";
import DataTable, { type Column } from "../../components/DataTable.vue";
import EmptyState from "../../components/EmptyState.vue";
import FilterBar from "../../components/FilterBar.vue";
import PageHeader from "../../components/PageHeader.vue";
import StatusTag from "../../components/StatusTag.vue";
import WorkPage from "../../components/WorkPage.vue";
import { useAction } from "../../composables/useAction";
import { useLoader } from "../../composables/useLoader";
import { describeError } from "../../lib/errors";
import { formatTime, fromNow, isPast } from "../../lib/format";
import { CHANNEL, ROLE, type Tone } from "../../lib/labels";
import { toast } from "../../lib/toast";
import { session } from "../../state/session";
import IssueKeyModal from "./IssueKeyModal.vue";
import IssuedKeyModal from "./IssuedKeyModal.vue";

const { busy, run } = useAction();
const keys = useLoader(listKeys);
const users = useLoader(listUsers);

type State = "valid" | "expired" | "revoked";
const STATE: Record<State, { label: string; tone: Tone }> = {
  valid: { label: "有效", tone: "success" },
  expired: { label: "已过期", tone: "neutral" },
  revoked: { label: "已吊销", tone: "neutral" },
};
const stateOf = (key: ApiKey): State => {
  if (key.revoked_at !== null) return "revoked";
  return key.expires_at !== null && isPast(key.expires_at) ? "expired" : "valid";
};

const state = ref<State | "all">("all");
const keyword = ref("");
const matching = computed(() => {
  const wanted = keyword.value.trim().toLowerCase();
  return (keys.data.value ?? []).filter((key) =>
    `${key.user} ${key.prefix} ${key.label}`.toLowerCase().includes(wanted),
  );
});
const shown = computed(() =>
  keys.data.value === null
    ? null
    : matching.value.filter((key) => state.value === "all" || stateOf(key) === state.value),
);
const options = computed(() => [
  { value: "all" as const, label: "全部", count: matching.value.length },
  ...(Object.keys(STATE) as State[]).map((value) => ({
    value,
    label: STATE[value].label,
    count: matching.value.filter((key) => stateOf(key) === value).length,
  })),
]);

const projectsOf = (key: ApiKey): string => {
  if (key.role === "admin") return "全部项目";
  const joined = users.data.value?.find((user) => user.name === key.user)?.projects ?? [];
  return joined.map((project) => project.name).join("、") || "未加入项目";
};

const columns: Column<ApiKey>[] = [
  { key: "user", title: "成员", width: 130, compare: (a, b) => a.user.localeCompare(b.user, "zh-CN") },
  { key: "role", title: "角色", width: 76 },
  { key: "projects", title: "授权项目" },
  { key: "prefix", title: "Key", width: 210 },
  {
    key: "last_used_at",
    title: "最近使用",
    width: 120,
    compare: (a, b) => (a.last_used_at ?? "").localeCompare(b.last_used_at ?? ""),
  },
  { key: "last_channel", title: "最近入口", width: 92 },
  { key: "expires_at", title: "有效期", width: 150 },
  { key: "state", title: "状态", width: 88 },
  { key: "actions", title: "操作", width: 80 },
];

const issuing = ref(false);
const issued = ref<IssuedKey | null>(null);
function showIssued(key: IssuedKey): void {
  issuing.value = false;
  issued.value = key;
  void keys.reload();
}

const revoking = ref<ApiKey | null>(null);
const refusal = ref<string | null>(null);
function askRevoke(key: ApiKey): void {
  refusal.value = null;
  revoking.value = key;
}
const isOwn = (key: ApiKey): boolean => key.key_id === session.principal?.key_id;
const revoke = (key: ApiKey) =>
  run(
    async () => {
      await revokeKey(key.prefix);
      revoking.value = null;
      toast.success(`已吊销 ${key.user} 的 Key`);
      await keys.reload();
    },
    (error) => {
      if (!(error instanceof ApiError) || error.code !== "LAST_ADMIN_KEY") return false;
      refusal.value = describeError(error).message;
      return true;
    },
  );
</script>

<template>
  <WorkPage>
    <PageHeader
      title="Key 管理"
      description="一把 Key 同时用于 Web、MCP 和 CLI。吊销后，三个入口立即失效。"
    >
      <template #actions>
        <Button
          type="primary"
          @click="issuing = true"
        >
          <template #icon>
            <PlusOutlined aria-hidden="true" />
          </template>
          签发 Key
        </Button>
      </template>
    </PageHeader>
    <FilterBar
      v-model:selected="state"
      v-model:keyword="keyword"
      :options="options"
      search-label="按成员、前缀或用途筛选"
    />
    <DataTable
      label="Key"
      :columns="columns"
      :rows="shown"
      :row-key="(row) => row.key_id"
      :error="keys.error.value"
      :retry="keys.reload"
    >
      <template #cell-user="{ row }">
        {{ row.user }}
      </template>
      <template #cell-role="{ row }">
        <StatusTag :label="ROLE[row.role]" />
      </template>
      <template #cell-projects="{ row }">
        {{ projectsOf(row) }}
      </template>
      <template #cell-prefix="{ row }">
        <span class="mono">vcl_{{ row.prefix }}_••••••</span>
        <div
          v-if="row.label || isOwn(row)"
          class="label muted"
        >
          {{ row.label }}{{ isOwn(row) ? "（当前登录使用）" : "" }}
        </div>
      </template>
      <template #cell-last_used_at="{ row }">
        <time
          v-if="row.last_used_at"
          :datetime="row.last_used_at"
          :title="formatTime(row.last_used_at)"
        >{{ fromNow(row.last_used_at) }}</time>
        <span
          v-else
          class="muted"
        >从未使用</span>
      </template>
      <template #cell-last_channel="{ row }">
        {{ row.last_channel ? CHANNEL[row.last_channel] : "" }}
      </template>
      <template #cell-expires_at="{ row }">
        <span class="tabular">{{ row.expires_at ? formatTime(row.expires_at) : "长期有效" }}</span>
      </template>
      <template #cell-state="{ row }">
        <StatusTag v-bind="STATE[stateOf(row)]" />
      </template>
      <template #cell-actions="{ row }">
        <button
          v-if="row.revoked_at === null"
          type="button"
          class="plain-button"
          :aria-label="`吊销 ${row.user} 的 Key ${row.prefix}`"
          @click="askRevoke(row)"
        >
          吊销
        </button>
      </template>
      <template #empty>
        <EmptyState
          title="没有符合条件的 Key"
          description="换一个状态或关键词试试。"
        />
      </template>
    </DataTable>
    <p class="note muted">
      要更改角色或授权项目，请前往
      <RouterLink :to="{ name: 'admin-members' }">
        成员与角色
      </RouterLink>。
    </p>
    <IssueKeyModal
      v-if="issuing"
      :users="users.data.value ?? []"
      @close="issuing = false"
      @issued="showIssued"
    />
    <IssuedKeyModal
      v-if="issued !== null"
      :issued="issued"
      @close="issued = null"
    />
    <Modal
      :open="revoking !== null"
      :title="`吊销 ${revoking?.user ?? ''} 的 Key？`"
      ok-text="吊销"
      ok-type="danger"
      :confirm-loading="busy"
      :ok-button-props="{ disabled: refusal !== null }"
      @ok="revoking && revoke(revoking)"
      @cancel="revoking = null"
    >
      <Alert
        v-if="refusal !== null"
        type="error"
        show-icon
        role="alert"
        :message="refusal"
      />
      <template v-else-if="revoking !== null">
        <p>
          <span class="mono">vcl_{{ revoking.prefix }}_••••••</span>
          的 Web 会话、MCP 和 CLI 会立即失效，不能恢复。
        </p>
        <p v-if="isOwn(revoking)">
          <strong>你正在用这把 Key 登录，吊销后会马上退出。</strong>
        </p>
      </template>
    </Modal>
  </WorkPage>
</template>

<style scoped>
.label {
  font-size: var(--font-xs);
}

.note {
  margin-top: var(--space-3);
}
</style>
