import { computed, type ComputedRef, reactive, watch } from "vue";
import { type LocationQueryRaw, type LocationQueryValue, useRoute, useRouter } from "vue-router";

export type Filters<K extends string> = Record<K, string>;

export interface AddressFilters<K extends string> {
  /** What the form shows; counts from the moment `apply` is called. */
  draft: Filters<K>;
  /** What the list shows. */
  applied: ComputedRef<Filters<K>>;
  page: ComputedRef<number>;
  /** Call this now, and again whenever the list has to show something else. */
  follow: (load: () => unknown) => void;
  /** Show the list for what is in the form, plus these changes. */
  apply: (changes?: Partial<Filters<K>>) => void;
  toPage: (page: number) => void;
}

function firstOf(value: LocationQueryValue | LocationQueryValue[] | undefined): string {
  return String((Array.isArray(value) ? value[0] : value) ?? "");
}

/**
 * The filters and the page number of a list, kept in the address. Coming back
 * from a record that was opened then shows the same list again, and another
 * page can link to just the part that matters.
 */
export function useAddressFilters<K extends string>(names: readonly K[]): AddressFilters<K> {
  const route = useRoute();
  const router = useRouter();
  // The route is everybody's: once this page is being left, the address is
  // the next page's.
  const ownPath = route.path;

  const applied = computed(
    () => Object.fromEntries(names.map((name) => [name, firstOf(route.query[name])])) as Filters<K>,
  );
  const page = computed(() => Math.max(1, Math.floor(Number(firstOf(route.query.page))) || 1));
  const draft = reactive({ ...applied.value }) as Filters<K>;
  let load: () => unknown = () => undefined;

  watch(
    () => route.fullPath,
    () => {
      if (route.path !== ownPath) return;
      Object.assign(draft, applied.value);
      load();
    },
  );

  function show(filters: Filters<K>, toPage: number): void {
    const query: LocationQueryRaw = {};
    for (const name of names) {
      const value = filters[name].trim();
      if (value !== "") query[name] = value;
    }
    if (toPage > 1) query.page = String(toPage);
    // Asking for the same thing again is asking for fresh data. The address
    // stays as it is then, so nothing else would notice.
    if (router.resolve({ query }).fullPath === route.fullPath) load();
    // Not a step of its own for the browser's back button.
    else void router.replace({ query });
  }

  return {
    draft,
    applied,
    page,
    follow(loadList) {
      load = loadList;
      load();
    },
    apply(changes = {}) {
      Object.assign(draft, changes);
      show(draft, 1);
    },
    toPage(next) {
      show(applied.value, next);
    },
  };
}
