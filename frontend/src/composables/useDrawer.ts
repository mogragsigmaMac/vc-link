import { Modal } from "ant-design-vue";
import { computed, onBeforeUnmount, onMounted, type ComputedRef, type Ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { session } from "../state/session";

export interface Drawer {
  /** Code of the open item, or null. */
  openCode: ComputedRef<string | null>;
  creating: ComputedRef<boolean>;
  isOpen: ComputedRef<boolean>;
  open: (code: string) => Promise<void>;
  create: (preset?: Record<string, string>) => Promise<void>;
  close: () => Promise<void>;
}

/** The detail drawer lives in the address, so links, Back, and reload all restore it. */
export function useDrawer(): Drawer {
  const route = useRoute();
  const router = useRouter();
  const openCode = computed(() => (typeof route.query.ref === "string" ? route.query.ref : null));
  const creating = computed(() => route.query.new === "1");
  const go = async (query: Record<string, string>): Promise<void> => {
    await router.push({ query });
  };
  return {
    openCode,
    creating,
    isOpen: computed(() => openCode.value !== null || creating.value),
    open: (code) => go({ ref: code }),
    create: (preset = {}) => go({ new: "1", ...preset }),
    close: () => go({}),
  };
}

export const confirmDiscard = (): Promise<boolean> =>
  new Promise((resolve) => {
    Modal.confirm({
      title: "放弃未保存的内容？",
      content: "离开后，本次填写的内容不会保留。",
      okText: "放弃",
      okType: "danger",
      cancelText: "继续编辑",
      onOk: () => resolve(true),
      onCancel: () => resolve(false),
    });
  });

/** Ask before any navigation that would drop unsaved text. */
export function useUnsavedGuard(dirty: Readonly<Ref<boolean>>): void {
  const router = useRouter();
  const removeGuard = router.beforeEach(async () => {
    // A revoked session cannot save anything, so do not hold the person on the page.
    if (!dirty.value || session.principal === null) return true;
    return confirmDiscard();
  });
  const warn = (event: BeforeUnloadEvent): void => {
    if (dirty.value) event.preventDefault();
  };
  onMounted(() => window.addEventListener("beforeunload", warn));
  onBeforeUnmount(() => {
    removeGuard();
    window.removeEventListener("beforeunload", warn);
  });
}
