<script setup lang="ts">
import { Modal, Radio, RadioGroup, Textarea } from "ant-design-vue";
import { computed, ref } from "vue";
import { RouterLink } from "vue-router";
import { acknowledgeImpact } from "../api/qa";
import type { ImpactFlag, ImpactResolution } from "../api/types";
import { useAction } from "../composables/useAction";
import { impactReason } from "../lib/impact";
import { toast } from "../lib/toast";
import FormField from "./FormField.vue";
import RefSelect from "./RefSelect.vue";

const props = defineProps<{ project: string; flag: ImpactFlag }>();
const emit = defineEmits<{ close: []; acknowledged: [] }>();
const { busy, run } = useAction();

const resolution = ref<ImpactResolution>("linked_tasks");
const tasks = ref<string[]>([]);
const reason = ref("");
const attempted = ref(false);

const taskError = computed(() =>
  attempted.value && resolution.value === "linked_tasks" && tasks.value.length === 0
    ? "请至少选择一个任务。"
    : null,
);
const reasonError = computed(() =>
  attempted.value && resolution.value === "no_code_change" && reason.value.trim() === ""
    ? "请说明为什么不需要改代码。"
    : null,
);
const newTask = computed(() => ({
  name: "tasks",
  params: { project: props.project },
  query: {
    new: "1",
    ...(props.flag.source.kind === "feedback" ? { addresses: props.flag.source.code } : {}),
  },
}));

async function submit(): Promise<void> {
  attempted.value = true;
  if (taskError.value !== null || reasonError.value !== null) return;
  const note = reason.value.trim();
  const done = await run(async () => {
    await acknowledgeImpact(
      props.project,
      props.flag.code,
      resolution.value === "linked_tasks"
        ? { resolution: "linked_tasks", task_refs: tasks.value, reason: note || null }
        : { resolution: "no_code_change", reason: note },
    );
  });
  if (!done) return;
  toast.success(`已确认 ${props.flag.code}`);
  emit("acknowledged");
}
</script>

<template>
  <Modal
    open
    :title="`确认影响 ${flag.code}：${flag.entity.code} ${flag.entity.title}`"
    ok-text="确认影响"
    :confirm-loading="busy"
    @ok="submit"
    @cancel="emit('close')"
  >
    <form
      class="ack"
      @submit.prevent="submit"
    >
      <p>{{ impactReason(flag) }}。这个条目需要改动吗？</p>
      <RadioGroup
        v-model:value="resolution"
        aria-label="处理方式"
      >
        <Radio value="linked_tasks">
          由任务完成改动
        </Radio>
        <Radio value="no_code_change">
          不需要改代码
        </Radio>
      </RadioGroup>
      <FormField
        v-if="resolution === 'linked_tasks'"
        v-slot="{ id }"
        label="关联任务"
        required
        :error="taskError"
      >
        <RefSelect
          :id="id"
          v-model="tasks"
          :project="project"
          :kinds="['dev_task']"
          multiple
          placeholder="选择承接改动的任务"
        />
        <p class="muted create">
          没有合适的任务？<RouterLink :to="newTask">
            新建任务
          </RouterLink>
        </p>
      </FormField>
      <FormField
        v-slot="{ id }"
        :label="resolution === 'no_code_change' ? '原因' : '补充说明'"
        :required="resolution === 'no_code_change'"
        :error="reasonError"
      >
        <Textarea
          :id="id"
          v-model:value="reason"
          :auto-size="{ minRows: 2, maxRows: 6 }"
        />
      </FormField>
    </form>
  </Modal>
</template>

<style scoped>
.ack {
  display: grid;
  gap: var(--space-4);
}

.create {
  font-size: var(--font-sm);
}
</style>
