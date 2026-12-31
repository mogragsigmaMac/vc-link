import { ref, type Ref } from "vue";
import { ApiError } from "../api/client";
import { describeError } from "../lib/errors";
import { confirmAccount } from "../state/session";
import { toast } from "../lib/toast";

export interface Action {
  busy: Ref<boolean>;
  /**
   * Run one write at a time. Resolves to whether it succeeded. `onError` may return true to show
   * the failure itself; otherwise it becomes a toast.
   */
  run: (work: () => Promise<void>, onError?: (error: unknown) => boolean) => Promise<boolean>;
}

export function useAction(): Action {
  const busy = ref(false);

  async function run(
    work: () => Promise<void>,
    onError: (error: unknown) => boolean = () => false,
  ): Promise<boolean> {
    if (busy.value) return false;
    busy.value = true;
    try {
      await work();
      return true;
    } catch (error) {
      if (error instanceof ApiError && error.code === "USER_DISABLED") await confirmAccount();
      // A 401 has already moved the person to the login page with an explanation.
      if (error instanceof ApiError && error.status === 401) return false;
      if (!onError(error)) {
        const { message, detail } = describeError(error);
        toast.error(detail === null ? message : `${message}（${detail}）`);
      }
      return false;
    } finally {
      busy.value = false;
    }
  }

  return { busy, run };
}
