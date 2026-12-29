import { nextTick } from "vue";
import { onBeforeRouteLeave } from "vue-router";

/**
 * Coming back to a long page from a record that was opened in it shows the
 * place where it was left. The browser does that by itself, but right away,
 * when a page that has to fetch its content is still empty. So the page calls
 * the returned function once the content is there.
 *
 * The place is noted in the entry of the browser's history: the same page
 * opened from the menu is another entry, and starts at the top.
 */
export function useReturnToPlace(): () => Promise<void> {
  onBeforeRouteLeave(() => {
    history.replaceState({ ...history.state, leftAt: window.scrollY }, "");
  });

  return async () => {
    const { leftAt, ...state } = history.state ?? {};
    if (leftAt === undefined) return;
    // Only once: reloading the page is not coming back to it.
    history.replaceState(state, "");
    await nextTick();
    window.scrollTo({ top: leftAt });
  };
}
