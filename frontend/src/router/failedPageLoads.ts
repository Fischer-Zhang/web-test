import { ElMessageBox } from "element-plus";
import type { Router } from "vue-router";

/**
 * Every page is a file of its own, and a deploy replaces them all. A tab that
 * was open before then asks for files that are gone, and clicking a link did
 * nothing at all; the same while the connection is down. Say so, and offer to
 * load the site again at the page that was asked for.
 */
export function explainFailedPageLoads(router: Router): void {
  // Vite announces a file it couldn't load, then the router gets the same
  // error. Its text is different in every browser, so no use for recognising it.
  const failed = new WeakSet<Error>();
  window.addEventListener("vite:preloadError", (event) => failed.add(event.payload));

  let asking = false;
  router.onError(async (error: Error, to, from) => {
    if (!failed.has(error)) {
      // What the router does by itself as long as nobody listens.
      console.error(error);
      return;
    }
    if (asking) return;
    asking = true;
    const staysOnAPage = from.matched.length > 0;
    try {
      await ElMessageBox.confirm(
        "系統可能剛更新過，或是網路中斷。重新載入後會直接開啟你要去的頁面。",
        "頁面載入失敗",
        {
          type: "warning",
          confirmButtonText: "重新載入",
          cancelButtonText: "留在這一頁",
          showCancelButton: staysOnAPage,
        },
      );
    } catch {
      return;
    } finally {
      asking = false;
    }
    // Reloading, unlike opening the address, never takes the site itself from
    // the browser's cache, where the old version may still be.
    if (staysOnAPage) window.history.pushState(null, "", router.resolve(to).href);
    window.location.reload();
  });
}
