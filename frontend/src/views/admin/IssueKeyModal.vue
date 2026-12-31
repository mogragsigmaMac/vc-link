<script setup lang="ts">
import { Input, Modal, Select } from "ant-design-vue";
import { computed, ref } from "vue";
import { issueKey } from "../../api/admin";
import type { AdminUser, IssuedKey } from "../../api/types";
import FormField from "../../components/FormField.vue";
import { useAction } from "../../composables/useAction";
import { ROLE } from "../../lib/labels";

const props = defineProps<{ users: AdminUser[] }>();
const emit = defineEmits<{ close: []; issued: [key: IssuedKey] }>();
const { busy, run } = useAction();
const user = ref<string | undefined>();
const label = ref("");
const attempted = ref(false);

const FOREVER = 0;
const days = ref(90);
const lifetimes = [
  { value: 30, label: "30 天" },
  { value: 90, label: "90 天" },
  { value: 365, label: "1 年" },
  { value: FOREVER, label: "长期有效" },
];
const options = computed(() =>
  props.users
    .filter((item) => item.status === "active")
    .map((item) => ({ value: item.name, label: `${item.name}（${ROLE[item.role]}）` })),
);

async function issue(): Promise<void> {
  attempted.value = true;
  const name = user.value;
  if (name === undefined) return;
  await run(async () => {
    const lifetime = days.value === FOREVER ? null : days.value;
    emit("issued", await issueKey(name, label.value.trim() || null, lifetime));
  });
}
</script>

<template>
  <Modal
    open
    title="签发 Key"
    ok-text="签发"
    :confirm-loading="busy"
    @ok="issue"
    @cancel="emit('close')"
  >
    <form
      class="issue"
      @submit.prevent="issue"
    >
      <FormField
        v-slot="{ id }"
        label="成员"
        required
        hint="新成员请先在“成员与角色”中添加。"
        :error="attempted && user === undefined ? '请选择成员。' : null"
      >
        <Select
          :id="id"
          v-model:value="user"
          :options="options"
          placeholder="选择成员"
          option-filter-prop="label"
          show-search
        />
      </FormField>
      <FormField
        v-slot="{ id }"
        label="用途"
      >
        <Input
          :id="id"
          v-model:value="label"
          placeholder="例如：办公电脑、Agent"
        />
      </FormField>
      <FormField
        v-slot="{ id }"
        label="有效期"
      >
        <Select
          :id="id"
          v-model:value="days"
          :options="lifetimes"
        />
      </FormField>
    </form>
  </Modal>
</template>

<style scoped>
.issue {
  display: grid;
  gap: var(--space-4);
}
</style>
