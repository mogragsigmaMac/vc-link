<script setup lang="ts" generic="Row extends object">
import { Skeleton, Table } from "ant-design-vue";
import { computed } from "vue";
import ErrorNotice from "./ErrorNotice.vue";

export interface Column<R> {
  key: string;
  title: string;
  width?: number;
  /** Left out while the detail drawer takes up part of the page. */
  secondary?: boolean;
  compare?: (a: R, b: R) => number;
}

const props = defineProps<{
  label: string;
  columns: Column<Row>[];
  rows: readonly Row[] | null;
  rowKey: (row: Row) => string;
  error?: unknown;
  retry?: () => unknown;
  /** Key of the row shown in the drawer. */
  selected?: string | null;
  compact?: boolean;
  /** Makes whole rows clickable. The row's own link stays the keyboard path. */
  openRow?: (row: Row) => unknown;
}>();
defineSlots<{
  [cell: `cell-${string}`]: (props: { row: Row }) => unknown;
  empty: () => unknown;
}>();

const shown = computed(() =>
  props.columns.filter((column) => !(props.compact && column.secondary)),
);
const antColumns = computed(() =>
  shown.value.map(({ key, title, width, compare }) => ({
    key,
    title,
    width,
    sorter: compare,
  })),
);
const minWidth = computed(() =>
  shown.value.reduce((total, column) => total + (column.width ?? (props.compact ? 150 : 220)), 0),
);

function onRow(row: Row) {
  return {
    onClick: (event: MouseEvent) => {
      const target = event.target as Element;
      if (target.closest("a, button, input") === null) props.openRow?.(row);
    },
  };
}
</script>

<template>
  <ErrorNotice
    v-if="error && rows === null"
    :error="error"
    :retry="retry"
  />
  <div
    v-else
    class="data-table"
    :class="{ clickable: openRow }"
    role="region"
    :aria-label="label"
    :aria-busy="rows === null"
  >
    <Skeleton
      v-if="rows === null"
      class="skeleton"
      active
      :title="false"
      :paragraph="{ rows: 6, width: '100%' }"
    />
    <Table
      v-else-if="rows.length > 0"
      size="middle"
      table-layout="fixed"
      :columns="antColumns"
      :data-source="(rows as Row[])"
      :row-key="rowKey"
      :row-class-name="(row: Row) => (rowKey(row) === selected ? 'selected' : '')"
      :custom-row="onRow"
      :scroll="{ x: minWidth }"
      :show-sorter-tooltip="false"
      :pagination="
        rows.length > 50 ? { pageSize: 50, showSizeChanger: false, size: 'small' } : false
      "
    >
      <template #bodyCell="{ column, record }">
        <slot
          :name="`cell-${String(column.key)}`"
          :row="(record as Row)"
        />
      </template>
    </Table>
    <slot
      v-else
      name="empty"
    />
  </div>
</template>

<style scoped>
.data-table {
  overflow: hidden;
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  background: var(--color-surface);
}

.skeleton {
  padding: var(--space-5);
}

.data-table :deep(.ant-table-thead > tr > th) {
  color: var(--color-text-secondary);
  font-size: var(--font-sm);
  font-weight: 600;
}

.data-table :deep(.ant-table-thead > tr > th::before) {
  display: none;
}

.data-table :deep(.ant-table-tbody > tr:last-child > td) {
  border-bottom: 0;
}

.clickable :deep(.ant-table-row) {
  cursor: pointer;
}

.data-table :deep(.selected > td) {
  background: var(--color-primary-soft) !important;
}

.data-table :deep(.ant-table-pagination) {
  padding: 0 var(--space-4);
}
</style>
