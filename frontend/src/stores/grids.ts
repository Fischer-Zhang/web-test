import { defineStore } from "pinia";
import { ref } from "vue";

import { apiClient } from "@/api/client";
import type { GridListItem } from "@/types/api";

/**
 * The tables that the database's configuration describes, for the menu and
 * for turning table names into page names. They hardly ever change, so they
 * are read once.
 */
export const useGridsStore = defineStore("grids", () => {
  const grids = ref<GridListItem[]>([]);
  let request: Promise<void> | null = null;

  function ensureLoaded(): Promise<void> {
    request ??= apiClient
      .get<GridListItem[]>("/grids")
      .then(({ data }) => {
        grids.value = data;
      })
      .catch(() => {
        // The page itself reports that the server is out of reach; whoever
        // asks next tries again.
        request = null;
      });
    return request;
  }

  return { grids, ensureLoaded };
});
