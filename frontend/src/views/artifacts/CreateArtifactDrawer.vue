<script setup lang="ts">
import { computed } from "vue";
import { useRoute } from "vue-router";
import type { Artifact, ArtifactKind } from "../../api/types";
import DetailDrawer from "../../components/DetailDrawer.vue";
import { useDrawer } from "../../composables/useDrawer";
import { toast } from "../../lib/toast";
import ArtifactForm from "./ArtifactForm.vue";
import { MODULES } from "./modules";

defineProps<{ project: string; kind: ArtifactKind }>();
const emit = defineEmits<{ saved: [] }>();
const route = useRoute();
const drawer = useDrawer();

const queryValue = (name: string): string | null => {
  const value = route.query[name];
  return typeof value === "string" ? value : null;
};
const parent = queryValue("prd");
const addresses = computed(() => queryValue("addresses"));

async function saved(artifact: Artifact): Promise<void> {
  toast.success(`已创建 ${artifact.code}`);
  emit("saved");
  await drawer.open(artifact.code);
}
</script>

<template>
  <DetailDrawer
    :title="MODULES[kind].create"
    @close="drawer.close"
  >
    <ArtifactForm
      :project="project"
      :kind="kind"
      :preset="parent === null ? {} : { prd: [parent] }"
      :addresses="addresses"
      @saved="saved"
      @cancel="drawer.close"
    />
  </DetailDrawer>
</template>
