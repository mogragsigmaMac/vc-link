<script setup lang="ts">
import { Alert, Button } from "ant-design-vue";
import { computed } from "vue";
import { describeError } from "../lib/errors";

const props = defineProps<{ error: unknown; retry?: () => unknown }>();
const text = computed(() => describeError(props.error));
</script>

<template>
  <Alert
    type="error"
    show-icon
    role="alert"
    :message="text.message"
    :description="text.detail ?? undefined"
  >
    <template
      v-if="retry"
      #action
    >
      <Button
        size="small"
        @click="retry()"
      >
        重试
      </Button>
    </template>
  </Alert>
</template>
