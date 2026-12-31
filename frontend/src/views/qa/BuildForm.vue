<script setup lang="ts">
import { Button, Checkbox, Input } from "ant-design-vue";
import { computed, reactive, ref } from "vue";
import { registerBuild } from "../../api/artifacts";
import FormField from "../../components/FormField.vue";
import MarkdownEditor from "../../components/MarkdownEditor.vue";
import { useAction } from "../../composables/useAction";
import { useUnsavedGuard } from "../../composables/useDrawer";

const props = defineProps<{ project: string }>();
const emit = defineEmits<{ saved: [buildRef: string]; cancel: [] }>();
const { busy, run } = useAction();
const draft = reactive({ build_ref: "", env_url: "", notes_md: "", baseline: false });
const attempted = ref(false);
const saved = ref(false);
useUnsavedGuard(
  computed(() => !saved.value && `${draft.build_ref}${draft.env_url}${draft.notes_md}` !== ""),
);

async function submit(): Promise<void> {
  attempted.value = true;
  const buildRef = draft.build_ref.trim();
  if (buildRef === "") return;
  await run(async () => {
    await registerBuild(props.project, {
      build_ref: buildRef,
      env_url: draft.env_url.trim() || null,
      notes_md: draft.notes_md,
      baseline: draft.baseline,
    });
    saved.value = true;
    emit("saved", buildRef);
  });
}
</script>

<template>
  <form
    class="build-form"
    novalidate
    @submit.prevent="submit"
  >
    <FormField
      v-slot="{ id }"
      label="构建标识"
      required
      hint="用提交、版本或镜像标识，例如 git:3f9a1c2。登记后测试会按它提交结果。"
      :error="attempted && draft.build_ref.trim() === '' ? '请填写构建标识。' : null"
    >
      <Input
        :id="id"
        v-model:value="draft.build_ref"
        class="mono"
      />
    </FormField>
    <FormField
      v-slot="{ id }"
      label="测试环境地址"
    >
      <Input
        :id="id"
        v-model:value="draft.env_url"
        placeholder="https://"
      />
    </FormField>
    <FormField
      v-slot="{ id }"
      label="构建说明"
    >
      <MarkdownEditor
        :id="id"
        v-model="draft.notes_md"
        :rows="5"
      />
    </FormField>
    <Checkbox v-model:checked="draft.baseline">
      设为基线（替换当前基线）
    </Checkbox>
    <div class="form-actions">
      <Button
        type="primary"
        html-type="submit"
        :loading="busy"
      >
        登记
      </Button>
      <Button @click="emit('cancel')">
        取消
      </Button>
    </div>
  </form>
</template>

<style scoped>
.build-form {
  display: grid;
  gap: var(--space-4);
}
</style>
