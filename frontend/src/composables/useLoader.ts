import { ref, shallowRef, watch, type Ref, type ShallowRef, type WatchSource } from "vue";

export interface Loader<T> {
  data: ShallowRef<T | null>;
  error: ShallowRef<unknown>;
  loading: Ref<boolean>;
  reload: () => Promise<void>;
}

/**
 * Load now and whenever a source changes. Changing a source clears the old data; `reload` keeps
 * it on screen until the new data arrives. Answers to superseded requests are dropped.
 */
export function useLoader<T>(load: () => Promise<T>, sources: WatchSource[] = []): Loader<T> {
  const data = shallowRef<T | null>(null);
  const error = shallowRef<unknown>(null);
  const loading = ref(false);
  let latest = 0;

  async function reload(): Promise<void> {
    const request = ++latest;
    loading.value = true;
    try {
      const result = await load();
      if (request !== latest) return;
      data.value = result;
      error.value = null;
    } catch (caught) {
      if (request !== latest) return;
      error.value = caught;
    }
    loading.value = false;
  }

  watch(
    sources,
    () => {
      data.value = null;
      error.value = null;
      void reload();
    },
    { immediate: true },
  );

  return { data, error, loading, reload };
}
