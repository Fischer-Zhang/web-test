import { afterEach, describe, expect, it, vi } from "vitest";

import { useReturnToPlace } from "../useReturnToPlace";

let leave: () => void;
vi.mock("vue-router", () => ({
  onBeforeRouteLeave: (guard: () => void) => {
    leave = guard;
  },
}));

afterEach(() => vi.unstubAllGlobals());

describe("useReturnToPlace", () => {
  it("shows the place where the page was left, once", async () => {
    const entry = {
      state: { position: 3 } as Record<string, unknown>,
      replaceState(state: Record<string, unknown>) {
        this.state = state;
      },
    };
    const scrollTo = vi.fn();
    vi.stubGlobal("history", entry);
    vi.stubGlobal("window", { scrollY: 1200, scrollTo });

    const returnToPlace = useReturnToPlace();
    await returnToPlace();
    expect(scrollTo).not.toHaveBeenCalled();

    leave();
    await returnToPlace();
    await returnToPlace();
    expect(scrollTo).toHaveBeenCalledExactlyOnceWith({ top: 1200 });
    // What the router keeps in the same entry is still there.
    expect(entry.state).toEqual({ position: 3 });
  });
});
