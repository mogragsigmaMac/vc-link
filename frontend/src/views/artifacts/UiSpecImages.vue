<script setup lang="ts">
import { Image, ImagePreviewGroup, Input } from "ant-design-vue";
import { ref } from "vue";
import { getUiSpec, uiSpecImageUrl, uploadUiSpecImage } from "../../api/artifacts";
import DetailSection from "../../components/DetailSection.vue";
import ErrorNotice from "../../components/ErrorNotice.vue";
import FileButton from "../../components/FileButton.vue";
import { useAction } from "../../composables/useAction";
import { useLoader } from "../../composables/useLoader";
import { toast } from "../../lib/toast";

const props = defineProps<{ project: string; code: string; writable: boolean }>();
const { busy, run } = useAction();
const caption = ref("");
const spec = useLoader(() => getUiSpec(props.project, props.code), [() => props.code]);

const upload = (files: File[]) =>
  run(async () => {
    for (const file of files) {
      await uploadUiSpecImage(props.project, props.code, file, caption.value.trim());
    }
    caption.value = "";
    toast.success(`已上传 ${files.length} 张示例图`);
    await spec.reload();
  });
</script>

<template>
  <DetailSection title="示例图">
    <ErrorNotice
      v-if="spec.error.value"
      :error="spec.error.value"
      :retry="spec.reload"
    />
    <template v-else-if="spec.data.value !== null">
      <p
        v-if="spec.data.value.images.length === 0"
        class="muted"
      >
        还没有示例图。
      </p>
      <ImagePreviewGroup v-else>
        <ul class="images">
          <li
            v-for="image in spec.data.value.images"
            :key="image.id"
          >
            <Image
              class="picture"
              :src="uiSpecImageUrl(project, image.id)"
              :alt="image.caption || `${code} 示例图 ${image.sort_order + 1}`"
            />
            <p
              v-if="image.caption"
              class="caption muted"
            >
              {{ image.caption }}
            </p>
          </li>
        </ul>
      </ImagePreviewGroup>
    </template>
    <div
      v-if="writable"
      class="upload"
    >
      <Input
        v-model:value="caption"
        size="small"
        placeholder="图片说明（可选）"
        aria-label="图片说明"
      />
      <FileButton
        label="上传示例图"
        accept="image/png,image/jpeg,image/webp,image/gif"
        multiple
        :loading="busy"
        @files="upload"
      />
    </div>
  </DetailSection>
</template>

<style scoped>
.images {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: var(--space-3);
}

.images :deep(.ant-image) {
  width: 100%;
}

.images :deep(img.picture) {
  width: 100%;
  height: 150px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  background: var(--color-canvas);
  object-fit: contain;
}

.caption {
  font-size: var(--font-xs);
}

.upload {
  display: flex;
  gap: var(--space-2);
  margin-top: var(--space-3);
}
</style>
