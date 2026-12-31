<script setup lang="ts">
import { SearchOutlined } from "@ant-design/icons-vue";
import { AutoComplete, Input } from "ant-design-vue";
import { computed, onBeforeUnmount, ref } from "vue";
import { useRouter } from "vue-router";
import { resolveRef, searchItems } from "../api/artifacts";
import { ApiError } from "../api/client";
import { getEvidence } from "../api/qa";
import type { RefItem } from "../api/types";
import { useAction } from "../composables/useAction";
import { KIND, statusOf } from "../lib/labels";
import { codeRoute } from "../lib/routes";
import { toast } from "../lib/toast";
import StatusTag from "./StatusTag.vue";

const props = defineProps<{ project: string }>();
const router = useRouter();
const { run } = useAction();

const query = ref("");
const items = ref<RefItem[]>([]);
/** The query the current items answer, so "no match" never shows before the answer is in. */
const answered = ref("");
const failed = ref(false);
let timer: number | undefined;
let latest = 0;

const CODE = /^[a-z]{2,4}-\d+$/i;

/** A complete code names one item. Anything else is matched against titles. */
async function find(text: string): Promise<RefItem[]> {
  if (CODE.test(text)) {
    try {
      return [await resolveRef(props.project, text)];
    } catch (error) {
      if (!(error instanceof ApiError) || error.code !== "NOT_FOUND") throw error;
    }
  }
  return searchItems(props.project, text);
}

async function search(): Promise<void> {
  const text = query.value.trim();
  const request = ++latest;
  if (text === "") {
    items.value = [];
    answered.value = "";
    return;
  }
  try {
    const found = await find(text);
    if (request !== latest) return;
    items.value = found;
    failed.value = false;
  } catch {
    if (request !== latest) return;
    items.value = [];
    failed.value = true;
  }
  answered.value = text;
}

function changed(text: unknown): void {
  query.value = typeof text === "string" ? text : "";
  window.clearTimeout(timer);
  timer = window.setTimeout(() => void search(), 200);
}
onBeforeUnmount(() => window.clearTimeout(timer));

const options = computed(() => items.value.map((item) => ({ value: item.code, item })));
const emptyText = computed(() => {
  if (answered.value === "" || answered.value !== query.value.trim()) return null;
  return failed.value ? "搜索暂时不可用，请稍后重试" : `没有匹配“${answered.value}”的条目`;
});

async function open(code: string): Promise<void> {
  const route = codeRoute(props.project, code);
  if (route !== null) {
    await router.push(route);
    return;
  }
  const { owner } = await getEvidence(props.project, code);
  const ownerRoute = owner === null ? null : codeRoute(props.project, owner.code);
  if (ownerRoute === null) toast.info(`${code} 还没有被测试运行或反馈使用。`);
  else await router.push(ownerRoute);
}

function choose(code: unknown): void {
  if (typeof code !== "string") return;
  query.value = "";
  items.value = [];
  answered.value = "";
  void run(() => open(code));
}
</script>

<template>
  <AutoComplete
    class="global-search"
    :value="query"
    :options="options"
    :dropdown-match-select-width="440"
    :default-active-first-option="true"
    @search="changed"
    @select="choose"
  >
    <Input
      placeholder="按编号或名称搜索"
      aria-label="按编号或名称搜索"
      allow-clear
    >
      <template #prefix>
        <SearchOutlined
          class="muted"
          aria-hidden="true"
        />
      </template>
    </Input>
    <template #option="{ item }: { item: RefItem }">
      <span class="candidate">
        <span class="tabular code">{{ item.code }}</span>
        <span class="title">{{ item.title }}</span>
        <span class="muted">{{ KIND[item.kind] }}</span>
        <StatusTag
          v-if="item.status"
          v-bind="statusOf(item.status)"
        />
      </span>
    </template>
    <template
      v-if="emptyText !== null"
      #notFoundContent
    >
      <span class="muted">{{ emptyText }}</span>
    </template>
  </AutoComplete>
</template>

<style scoped>
.global-search {
  width: min(360px, 100%);
}

.candidate {
  display: flex;
  align-items: center;
  gap: var(--space-3);
}

.code {
  flex: none;
  min-width: 68px;
  font-weight: 600;
}

.title {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
}
</style>
