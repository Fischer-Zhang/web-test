import { describe, expect, it } from "vitest";

import { expandedNodes, itemsAbove, itemsBelow, treeOf, withAncestors } from "../tree";

interface Item {
  code: string;
  parent: string | null;
}

// Written as "code<parent"; only the order among siblings matters.
const items = (text: string): Item[] =>
  text.split(" ").map((word) => {
    const [code, parent] = word.split("<");
    return { code, parent: parent ?? null };
  });

const tree = (text: string) =>
  treeOf(
    items(text),
    (i) => i.code,
    (i) => i.parent,
  );
const show = (nodes: ReturnType<typeof tree>) => nodes.map((n) => `${"-".repeat(n.depth - 1)}${n.item.code}`).join(" ");

const SAMPLE = tree("a b a1<a a2<a b1<b a11<a1 a12<a1 a21<a2");
const at = (code: string) => SAMPLE.find((n) => n.item.code === code)!.item;

describe("treeOf", () => {
  it("puts everything below its parent and keeps the order of siblings", () => {
    expect(show(SAMPLE)).toBe("a -a1 --a11 --a12 -a2 --a21 b -b1");
    expect(SAMPLE.filter((n) => n.hasChildren).map((n) => n.item.code)).toEqual(["a", "a1", "a2", "b"]);
  });

  it("shows an item whose parent is missing at the top level", () => {
    expect(show(tree("x<gone x1<x a"))).toBe("x -x1 a");
  });

  it("doesn't lose, repeat or hang on items that are each other's parents", () => {
    expect(show(tree("a x<y y<x z<z"))).toBe("a x -y z");
  });

  it("is fine with nothing", () => {
    expect(treeOf([] as Item[], (i) => i.code, (i) => i.parent)).toEqual([]);
  });
});

describe("what is shown of it", () => {
  it("hides everything below a collapsed item, and only that", () => {
    const collapsed = (codes: string[]) => show(expandedNodes(SAMPLE, (i) => codes.includes(i.code)));
    expect(collapsed([])).toBe(show(SAMPLE));
    expect(collapsed(["a1"])).toBe("a -a1 -a2 --a21 b -b1");
    expect(collapsed(["a", "a1"])).toBe("a b -b1");
    // Nothing below it, so nothing to hide.
    expect(collapsed(["a21"])).toBe(show(SAMPLE));
  });

  it("keeps what is above a match, but not its neighbours", () => {
    const found = (codes: string[]) => show(withAncestors(SAMPLE, (i) => codes.includes(i.code)));
    expect(found(["a12"])).toBe("a -a1 --a12");
    expect(found(["a11", "a21"])).toBe("a -a1 --a11 -a2 --a21");
    expect(found(["a2"])).toBe("a -a2");
    expect(found(["b"])).toBe("b");
    expect(found([])).toBe("");
  });
});

it("finds what is below and above an item", () => {
  const codes = (list: Item[]) => list.map((i) => i.code);
  expect(codes(itemsBelow(SAMPLE, at("a")))).toEqual(["a1", "a11", "a12", "a2", "a21"]);
  expect(codes(itemsBelow(SAMPLE, at("a1")))).toEqual(["a11", "a12"]);
  expect(codes(itemsBelow(SAMPLE, at("b1")))).toEqual([]);
  expect(codes(itemsAbove(SAMPLE, at("a21")))).toEqual(["a2", "a"]);
  expect(codes(itemsAbove(SAMPLE, at("b")))).toEqual([]);
});
