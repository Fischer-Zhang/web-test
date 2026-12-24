import { ElMessageBox } from "element-plus";
import { onBeforeUnmount, onMounted } from "vue";
import { onBeforeRouteLeave, onBeforeRouteUpdate, type RouteLocationNormalized } from "vue-router";

// Every mounted editor registers how to find out whether it has unsaved
// edits. Only one page is on screen at a time, but the dialogs and the session
// handling (main.ts) need to ask without knowing which one that is.
const describers = new Set<() => string>();

/** What would be lost right now, e.g. 「修改 3 格、新增 1 筆」; "" for nothing. */
export function unsavedChanges(): string {
  return [...describers]
    .map((describe) => describe())
    .filter((text) => text !== "")
    .join("、");
}

export async function confirmLosing(what: string, action: string): Promise<boolean> {
  try {
    await ElMessageBox.confirm(`${what}，還沒有儲存。${action}後這些修改會不見。`, "還沒有儲存", {
      type: "warning",
      confirmButtonText: `${action}，不儲存`,
      cancelButtonText: "繼續編輯",
      // Enter should not throw the work away.
      autofocus: false,
    });
    return true;
  } catch {
    return false;
  }
}

/**
 * Ask before unsaved edits are lost, and only then: leaving for another page,
 * closing or reloading the tab, or -- by calling `confirmDiscard` -- the
 * page's own 放棄修改. `describe` returns what is unsaved, "" for nothing.
 */
export function useUnsavedGuard(describe: () => string): { confirmDiscard: () => Promise<boolean> } {
  function beforeUnload(event: BeforeUnloadEvent): void {
    // The browser shows its own wording; it only asks when told to.
    if (describe() !== "") event.preventDefault();
  }

  async function mayLeave(to: RouteLocationNormalized, from: RouteLocationNormalized): Promise<boolean> {
    // The same page with other filters in the address loses nothing.
    if (to.path === from.path) return true;
    const what = describe();
    return what === "" || (await confirmLosing(what, "離開"));
  }

  onMounted(() => {
    describers.add(describe);
    window.addEventListener("beforeunload", beforeUnload);
  });
  onBeforeUnmount(() => {
    describers.delete(describe);
    window.removeEventListener("beforeunload", beforeUnload);
  });
  onBeforeRouteLeave(mayLeave);
  // One table to another: the same route with another code.
  onBeforeRouteUpdate(mayLeave);

  async function confirmDiscard(): Promise<boolean> {
    const what = describe();
    return what === "" || (await confirmLosing(what, "放棄"));
  }

  return { confirmDiscard };
}
