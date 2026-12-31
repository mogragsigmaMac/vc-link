<script setup lang="ts">
import { DownloadOutlined } from "@ant-design/icons-vue";
import { Image, ImagePreviewGroup } from "ant-design-vue";
import type { Evidence } from "../api/types";
import { previewOf } from "../lib/evidence";
import { formatSize } from "../lib/format";
import { EVIDENCE_KIND } from "../lib/labels";
import LogPreview from "./LogPreview.vue";

defineProps<{ project: string; evidence: readonly Evidence[] }>();
</script>

<template>
  <ImagePreviewGroup>
    <ul class="evidence-list">
      <li
        v-for="item in evidence"
        :key="item.id"
        :class="previewOf(item)"
      >
        <Image
          v-if="previewOf(item) === 'image'"
          class="shot"
          :src="item.content_path"
          :alt="`${item.code} ${item.filename}`"
        />
        <video
          v-else-if="previewOf(item) === 'video'"
          :src="item.content_path"
          :aria-label="`${item.code} ${item.filename}`"
          controls
          preload="metadata"
        />
        <LogPreview
          v-else-if="previewOf(item) === 'text'"
          :project="project"
          :evidence="item"
        />
        <p class="caption">
          <span class="tabular">{{ item.code }}</span>
          <span class="muted name">{{ EVIDENCE_KIND[item.kind] }} · {{ item.filename }} · {{ formatSize(item.size) }}</span>
          <a
            :href="item.content_path"
            :download="item.filename"
            :aria-label="`下载 ${item.code}`"
          ><DownloadOutlined aria-hidden="true" /></a>
        </p>
      </li>
    </ul>
  </ImagePreviewGroup>
</template>

<style scoped>
.evidence-list {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
  gap: var(--space-4);
}

.evidence-list li {
  min-width: 0;
}

.evidence-list :deep(.ant-image) {
  width: 100%;
}

.evidence-list :deep(img.shot) {
  width: 100%;
  height: 150px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  background: var(--color-canvas);
  object-fit: contain;
}

video {
  width: 100%;
  border-radius: var(--radius);
  background: var(--color-console);
}

.caption {
  display: flex;
  align-items: baseline;
  gap: var(--space-2);
  margin-top: var(--space-1);
  font-size: var(--font-xs);
}

.name {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
