// The menu at the top of a page. What is in it is up to each function.

export interface NavLink {
  label: string;
  to: string;
}

export interface NavGroup {
  label: string;
  links: NavLink[];
}

export type NavEntry = NavLink | NavGroup;

function isCurrentLink({ to }: NavLink, path: string): boolean {
  // The first page of a function ("/param-console") is the beginning of the
  // address of all its other pages.
  const isFirstPage = to.lastIndexOf("/") === 0;
  return path === to || (!isFirstPage && path.startsWith(`${to}/`));
}

export function isCurrent(entry: NavEntry, path: string): boolean {
  return "links" in entry ? entry.links.some((l) => isCurrentLink(l, path)) : isCurrentLink(entry, path);
}
