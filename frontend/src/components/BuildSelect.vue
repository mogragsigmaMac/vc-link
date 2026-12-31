<script setup lang="ts">
import { Select } from "ant-design-vue";
import { computed, watch } from "vue";
import { listBuilds } from "../api/artifacts";
import { useLoader } from "../composables/useLoader";
import { describeError } from "../lib/errors";

const props = defineProps<{
  id?: string;
  project: string;
  /** What to choose when nothing is chosen yet: the newest build, or the baseline. */
  prefer: "latest" | "baseline";
}>();
const value = defineModel<string | null>({ required: true });
const builds = useLoader(() => listBuilds(props.project), [() => props.project]);
const options = computed(() =>
  (builds.data.value ?? []).map((build) => ({
    value: build.build_ref,
    label: build.is_baseline ? `${build.build_ref}（基线）` : build.build_ref,
  })),
);
watch(builds.data, (found) => {
  if (found === null || value.value !== null) return;
  const choice = props.prefer === "latest" ? found[0] : found.find((build) => build.is_baseline);
  value.value = choice?.build_ref ?? null;
});
</script>

<template>
  <Select
    :id="id"
    :value="value ?? undefined"
    :options="options"
    :loading="builds.loading.value"
    placeholder="选择构建"
    :not-found-content="
      builds.error.value ? describeError(builds.error.value).message : '还没有登记构建，请研发先登记'
    "
    show-search
    :allow-clear="prefer === 'baseline'"
    style="width: 100%"
    @change="(next: unknown) => (value = typeof next === 'string' ? next : null)"
  />
</template>
