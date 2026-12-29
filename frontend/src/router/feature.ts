import type { Component } from "vue";
import type { RouteMeta } from "vue-router";

// What the rest of the site has to know about one function. Every folder in
// src/features is a function, and its router.ts says this about it.

declare module "vue-router" {
  interface RouteMeta {
    /** Can be opened without logging in. */
    public?: boolean;
    requiresAdmin?: boolean;
    /** For the browser tab: the name of the function a page belongs to, or of
     * the page itself when it is one of the site's own. */
    title?: string;
    /** The address of the function's first page. The site's own pages have none. */
    home?: string;
  }
}

type Load = () => Promise<Component>;

/** What belongs to the site and not to a function (router/index.ts). */
type SitePage = "portal" | "admin-users";

interface FeaturePage<K extends string> {
  /** Below the function's own address. "" is its first page. */
  path: string;
  /** Names are shared by the whole site, so they start with the function's key. */
  name?: `${K}.${string}`;
  component?: Load;
  redirect?: { name: `${K}.${string}` | SitePage };
  meta?: Pick<RouteMeta, "requiresAdmin">;
}

export interface Feature<K extends string = string> {
  /** The name of the folder, and where every address begins: /param-console */
  key: K;
  title: string;
  description: string;
  /** Not finished: can be opened by its address, but isn't on the portal page. */
  hidden?: boolean;
  layout: Load;
  // NoInfer: the key alone decides what the names start with. Without it a name
  // with another beginning would count as one more key instead of as an error.
  pages: FeaturePage<NoInfer<K>>[];
}

/** Gives a type error for a page name that doesn't start with the key. */
export function defineFeature<const K extends string>(feature: Feature<K>): Feature<K> {
  return feature;
}
