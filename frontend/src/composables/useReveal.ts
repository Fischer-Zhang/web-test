import { nextTick, type Ref } from "vue";

type Reveal = (selector: string, options?: { focus?: boolean }) => Promise<void>;

const nextFrame = (): Promise<unknown> => new Promise(requestAnimationFrame);

/** A table that has only just been drawn is still working out its layout: how
 * wide the columns are, and with them how high the rows; how high its head is,
 * and with it how much of the rows can be seen at once. */
async function settled(el: HTMLElement): Promise<void> {
  const scroller = el.closest(".el-scrollbar__wrap");
  const layout = (): string => `${el.offsetTop} ${scroller?.clientHeight}`;
  let before = layout();
  for (let frames = 0, unchanged = 0; frames < 60 && unchanged < 4; frames++) {
    await nextFrame();
    unchanged = layout() === before ? unchanged + 1 : 0;
    before = layout();
  }
}

/**
 * Bring something inside `container` into view, once it has been rendered.
 * The tables scroll on their own, so a row added at the end, or a cell the
 * save refused, is easily out of sight.
 */
export function useReveal(container: Readonly<Ref<HTMLElement | null>>): Reveal {
  return async (selector, { focus = true } = {}) => {
    await nextTick();
    const el = container.value?.querySelector<HTMLElement>(selector);
    if (!el) return;
    await settled(el.closest("tr") ?? el);
    // "nearest" leaves the page where it is if the table can scroll by itself.
    el.scrollIntoView({ block: "nearest", inline: "nearest", behavior: "smooth" });
    if (focus) el.querySelector<HTMLInputElement>("input")?.focus({ preventScroll: true });
  };
}
