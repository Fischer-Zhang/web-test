import { describe, expect, it } from "vitest";

import { useLoad } from "../useLoad";

function deferred<T>() {
  let resolve!: (v: T) => void;
  let reject!: (e: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

describe("useLoad", () => {
  it("applies the data and clears an earlier problem", async () => {
    const applied: number[] = [];
    let fail = true;
    const { loading, problem, load } = useLoad(
      () => (fail ? Promise.reject(new Error("no")) : Promise.resolve(7)),
      (n) => applied.push(n),
    );
    expect(await load()).toBe(false);
    expect(problem.value).not.toBeNull();
    expect(loading.value).toBe(false);

    fail = false;
    expect(await load()).toBe(true);
    expect(problem.value).toBeNull();
    expect(applied).toEqual([7]);
  });

  it("ignores a slow old answer that arrives after a newer one", async () => {
    const answers = [deferred<string>(), deferred<string>()];
    const applied: string[] = [];
    let call = 0;
    const { loading, load } = useLoad(
      () => answers[call++].promise,
      (v) => applied.push(v),
    );
    const first = load();
    const second = load();
    answers[1].resolve("new");
    await second;
    expect(loading.value).toBe(false);
    answers[0].resolve("old");
    expect(await first).toBe(false);
    expect(applied).toEqual(["new"]);
  });

  it("does not report the failure of an outdated request", async () => {
    const answers = [deferred<string>(), deferred<string>()];
    let call = 0;
    const { problem, load } = useLoad(
      () => answers[call++].promise,
      () => undefined,
    );
    const first = load();
    const second = load();
    answers[0].reject(new Error("old"));
    await first;
    expect(problem.value).toBeNull();
    answers[1].resolve("ok");
    await second;
    expect(problem.value).toBeNull();
  });
});
