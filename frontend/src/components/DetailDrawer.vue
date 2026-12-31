<script setup lang="ts">
import { CloseOutlined } from "@ant-design/icons-vue";
import { Skeleton } from "ant-design-vue";
import { nextTick, onBeforeUnmount, onMounted, ref, useTemplateRef, watch } from "vue";
import ErrorNotice from "./ErrorNotice.vue";

const props = defineProps<{
  title: string;
  code?: string;
  wide?: boolean;
  loading?: boolean;
  error?: unknown;
  retry?: () => unknown;
}>();
const emit = defineEmits<{ close: [] }>();
const heading = useTemplateRef<HTMLHeadingElement>("heading");
const body = useTemplateRef<HTMLDivElement>("body");
const returnTo = ref<Element | null>(null);

function closeOnEscape(event: KeyboardEvent): void {
  if (event.key !== "Escape") return;
  // Escape belongs to the field or overlay in use first.
  const typing = event.target instanceof Element && event.target.closest("input, textarea");
  const overlays = document.querySelectorAll(".ant-modal-wrap, .ant-image-preview-wrap");
  if (typing || [...overlays].some((overlay) => overlay.checkVisibility())) return;
  emit("close");
}

onMounted(() => {
  returnTo.value = document.activeElement;
  heading.value?.focus({ preventScroll: true });
  window.addEventListener("keydown", closeOnEscape);
});
onBeforeUnmount(() => {
  window.removeEventListener("keydown", closeOnEscape);
  if (returnTo.value instanceof HTMLElement && returnTo.value.isConnected) returnTo.value.focus();
});
watch(
  () => props.code,
  async () => {
    await nextTick();
    body.value?.scrollTo({ top: 0 });
    heading.value?.focus({ preventScroll: true });
  },
);
</script>

<template>
  <aside
    class="detail-drawer"
    :class="{ wide }"
    aria-labelledby="drawer-title"
  >
    <header>
      <div class="heading">
        <h2
          id="drawer-title"
          ref="heading"
          tabindex="-1"
        >
          <span
            v-if="code"
            class="code"
          >{{ code }}</span>
          {{ title }}
        </h2>
        <slot name="tags" />
      </div>
      <button
        type="button"
        class="close"
        aria-label="关闭详情"
        @click="emit('close')"
      >
        <CloseOutlined aria-hidden="true" />
      </button>
      <div
        v-if="$slots.actions"
        class="actions"
      >
        <slot name="actions" />
      </div>
    </header>
    <div
      ref="body"
      class="body"
    >
      <ErrorNotice
        v-if="error"
        :error="error"
        :retry="retry"
      />
      <Skeleton
        v-else-if="loading"
        active
        :paragraph="{ rows: 8 }"
      />
      <slot v-else />
    </div>
  </aside>
</template>

<style scoped>
.detail-drawer {
  display: flex;
  flex: none;
  flex-direction: column;
  width: min(var(--drawer-width), 100%);
  border-left: 1px solid var(--color-border);
  background: var(--color-surface);
  animation: slide-in 200ms cubic-bezier(0.16, 1, 0.3, 1);
}

.wide {
  width: min(var(--drawer-wide-width), 100%);
}

@keyframes slide-in {
  from {
    transform: translateX(16px);
  }
}

header {
  display: grid;
  grid-template-columns: 1fr auto;
  gap: var(--space-2) var(--space-3);
  padding: var(--space-4) var(--space-5) var(--space-3);
  border-bottom: 1px solid var(--color-border);
}

.heading {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-1) var(--space-2);
  min-width: 0;
}

h2 {
  font-size: var(--font-lg);
  font-weight: 600;
  line-height: 1.5;
  overflow-wrap: anywhere;
}

h2:focus {
  outline: none;
}

.code {
  margin-right: var(--space-1);
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.close {
  width: 28px;
  height: 28px;
  border: 0;
  border-radius: var(--space-1);
  background: none;
  color: var(--color-text-secondary);
  cursor: pointer;
}

.close:hover {
  background: var(--color-canvas);
  color: var(--color-text);
}

.actions {
  display: flex;
  flex-wrap: wrap;
  grid-column: 1 / -1;
  gap: var(--space-2);
}

.body {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: var(--space-6);
  padding: var(--space-5);
  overflow-y: auto;
}

@media (max-width: 1199px) {
  .detail-drawer {
    position: absolute;
    z-index: 5;
    top: 0;
    right: 0;
    bottom: 0;
    box-shadow: 0 8px 32px rgb(31 35 40 / 16%);
  }
}
</style>
