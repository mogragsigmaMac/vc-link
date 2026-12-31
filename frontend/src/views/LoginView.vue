<script setup lang="ts">
import { Alert, Button, InputPassword } from "ant-design-vue";
import { ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { ApiError } from "../api/client";
import FormField from "../components/FormField.vue";
import { describeError } from "../lib/errors";
import { session, signIn } from "../state/session";

const route = useRoute();
const router = useRouter();
const apiKey = ref("");
const failure = ref<string | null>(null);
const busy = ref(false);

function explain(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === "KEY_REVOKED") return "这把 Key 已被吊销，请联系超管重新签发。";
    if (error.code === "KEY_EXPIRED") return "这把 Key 已过期，请联系超管重新签发。";
    if (error.code === "USER_DISABLED") return "你的账号已被停用，请联系超管。";
    if (error.status === 401) return "Key 无效，请检查是否完整复制。";
  }
  return describeError(error).message;
}

/** Only paths inside the app, so a crafted link cannot send people to another site. */
function destination(): string {
  const { next } = route.query;
  return typeof next === "string" && /^\/(?![/\\])/.test(next) ? next : "/inbox";
}

async function submit(): Promise<void> {
  const key = apiKey.value.trim();
  if (busy.value) return;
  if (key === "") {
    failure.value = "请输入 API Key。";
    return;
  }
  busy.value = true;
  failure.value = null;
  try {
    await signIn(key);
    await router.replace(destination());
  } catch (error) {
    failure.value = explain(error);
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <main class="login">
    <form
      novalidate
      @submit.prevent="submit"
    >
      <div class="brand">
        <img
          src="/favicon.svg"
          alt=""
          width="32"
          height="32"
        >
        <h1>登录 VC Link</h1>
      </div>
      <Alert
        v-if="session.notice !== null"
        type="warning"
        show-icon
        role="status"
        :message="session.notice"
      />
      <FormField
        v-slot="{ id }"
        label="API Key"
        hint="使用超管签发给你的个人 Key。它也用于 MCP 与 CLI。"
        :error="failure"
      >
        <InputPassword
          :id="id"
          v-model:value="apiKey"
          class="mono"
          size="large"
          placeholder="vcl_"
          autocomplete="current-password"
          autofocus
          :status="failure !== null ? 'error' : undefined"
        />
      </FormField>
      <Button
        type="primary"
        size="large"
        html-type="submit"
        block
        :loading="busy"
      >
        登录
      </Button>
    </form>
  </main>
</template>

<style scoped>
.login {
  display: grid;
  min-height: 100%;
  padding: var(--space-4);
  place-items: center;
}

form {
  display: grid;
  gap: var(--space-5);
  width: min(400px, 100%);
  padding: var(--space-8);
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  background: var(--color-surface);
}

.brand {
  display: flex;
  align-items: center;
  gap: var(--space-3);
}

h1 {
  font-size: var(--font-xl);
  font-weight: 600;
}
</style>
