<script setup lang="ts">
import { UploadOutlined } from "@ant-design/icons-vue";
import { Button } from "ant-design-vue";
import { useTemplateRef } from "vue";

defineProps<{ label: string; accept?: string; multiple?: boolean; loading?: boolean }>();
const emit = defineEmits<{ files: [files: File[]] }>();
const input = useTemplateRef<HTMLInputElement>("input");

function changed(): void {
  if (input.value === null) return;
  const files = [...(input.value.files ?? [])];
  // Clearing lets the same file be chosen again after a failed upload.
  input.value.value = "";
  if (files.length > 0) emit("files", files);
}
</script>

<template>
  <Button
    size="small"
    :loading="loading"
    @click="input?.click()"
  >
    <template #icon>
      <UploadOutlined />
    </template>
    {{ label }}
  </Button>
  <input
    ref="input"
    class="visually-hidden"
    type="file"
    tabindex="-1"
    :aria-label="`${label}文件`"
    :accept="accept"
    :multiple="multiple"
    @change="changed"
  >
</template>
