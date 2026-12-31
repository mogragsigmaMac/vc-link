<script setup lang="ts">
import { Button, Select, Textarea } from "ant-design-vue";
import { computed, ref } from "vue";
import { listFeedback, type TriageDecision } from "../../api/qa";
import FormField from "../../components/FormField.vue";
import { useLoader } from "../../composables/useLoader";

/** Close feedback without a fix: it repeats another one, or it is not a problem. */
const props = defineProps<{
  project: string;
  code: string;
  as: "duplicate" | "rejected";
  busy: boolean;
}>();
const emit = defineEmits<{ submit: [decision: TriageDecision]; cancel: [] }>();
const original = ref<string | undefined>();
const reason = ref("");
const attempted = ref(false);

const others = useLoader(async () =>
  props.as === "duplicate" ? listFeedback(props.project) : [],
);
const options = computed(() =>
  (others.data.value ?? [])
    .filter((item) => item.code !== props.code)
    .map((item) => ({ value: item.code, label: `${item.code} · ${item.title}` })),
);

function submit(): void {
  attempted.value = true;
  if (props.as === "duplicate") {
    if (original.value !== undefined) emit("submit", { duplicate_of: original.value });
  } else if (reason.value.trim() !== "") emit("submit", { reason: reason.value.trim() });
}
</script>

<template>
  <form
    class="close-form"
    @submit.prevent="submit"
  >
    <FormField
      v-if="as === 'duplicate'"
      v-slot="{ id }"
      label="与哪条反馈重复"
      required
      :error="attempted && original === undefined ? '请选择原反馈。' : null"
    >
      <Select
        :id="id"
        v-model:value="original"
        :options="options"
        :loading="others.loading.value"
        placeholder="按编号或标题选择"
        option-filter-prop="label"
        show-search
      />
    </FormField>
    <FormField
      v-else
      v-slot="{ id }"
      label="驳回原因"
      required
      :error="attempted && reason.trim() === '' ? '请写明驳回原因，提交人会看到。' : null"
    >
      <Textarea
        :id="id"
        v-model:value="reason"
        :auto-size="{ minRows: 2, maxRows: 6 }"
      />
    </FormField>
    <div class="form-actions">
      <Button
        type="primary"
        html-type="submit"
        :loading="busy"
      >
        {{ as === "duplicate" ? "标为重复" : "驳回反馈" }}
      </Button>
      <Button @click="emit('cancel')">
        取消
      </Button>
    </div>
  </form>
</template>

<style scoped>
.close-form {
  display: grid;
  gap: var(--space-4);
}
</style>
