<script setup lang="ts">
import { Button, Radio, RadioGroup } from "ant-design-vue";
import { computed, ref } from "vue";
import type { VerifyResult } from "../../api/types";
import BuildSelect from "../../components/BuildSelect.vue";
import EvidencePicker from "../../components/EvidencePicker.vue";
import FormField from "../../components/FormField.vue";

defineProps<{ project: string; busy: boolean }>();
const emit = defineEmits<{
  submit: [verification: { result: VerifyResult; build_ref: string; evidence_ids: string[] }];
}>();
const result = ref<VerifyResult>("pass");
const build = ref<string | null>(null);
const evidence = ref<string[]>([]);
const attempted = ref(false);
const evidenceError = computed(() =>
  attempted.value && evidence.value.length === 0 ? "请上传复验时的截图或日志。" : null,
);

function submit(): void {
  attempted.value = true;
  if (build.value === null || evidence.value.length === 0) return;
  emit("submit", { result: result.value, build_ref: build.value, evidence_ids: evidence.value });
}
</script>

<template>
  <form
    class="verify-form"
    @submit.prevent="submit"
  >
    <FormField
      label="复验结果"
      group
    >
      <RadioGroup v-model:value="result">
        <Radio value="pass">
          通过，关闭反馈
        </Radio>
        <Radio value="fail">
          未通过，重新打开
        </Radio>
      </RadioGroup>
    </FormField>
    <FormField
      v-slot="{ id }"
      label="复验构建"
      required
      :error="attempted && build === null ? '请选择复验所用的构建。' : null"
    >
      <BuildSelect
        :id="id"
        v-model="build"
        :project="project"
        prefer="latest"
      />
    </FormField>
    <FormField
      label="复验证据"
      required
      group
      :error="evidenceError"
    >
      <EvidencePicker
        v-model="evidence"
        :project="project"
        label="上传复验证据"
      />
    </FormField>
    <div class="form-actions">
      <Button
        type="primary"
        html-type="submit"
        :loading="busy"
      >
        提交复验
      </Button>
    </div>
  </form>
</template>

<style scoped>
.verify-form {
  display: grid;
  gap: var(--space-4);
}
</style>
