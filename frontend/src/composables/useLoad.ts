import { type Ref, ref } from "vue";

import { type ApiProblem, describeError } from "@/utils/apiError";

export interface Loader {
  loading: Ref<boolean>;
  /** Why the last attempt failed; shown by components/LoadProblem.vue. */
  problem: Ref<ApiProblem | null>;
  /** True when this call's data was applied. */
  load: () => Promise<boolean>;
}

/**
 * Fetch, then `apply` -- with the loading flag and the reason for a failure
 * kept for the template. When a second call starts before the first is done
 * (typing a new keyword, clicking through pages), only the last one counts:
 * a slow old answer must not replace a newer one.
 */
export function useLoad<T>(fetchData: () => Promise<T>, apply: (data: T) => void): Loader {
  const loading = ref(false);
  const problem = ref<ApiProblem | null>(null);
  let latest = 0;

  async function load(): Promise<boolean> {
    const mine = ++latest;
    loading.value = true;
    let data: T;
    try {
      data = await fetchData();
    } catch (err) {
      if (mine === latest) {
        problem.value = describeError(err);
        loading.value = false;
      }
      return false;
    }
    if (mine !== latest) return false;
    problem.value = null;
    loading.value = false;
    apply(data);
    return true;
  }

  return { loading, problem, load };
}
