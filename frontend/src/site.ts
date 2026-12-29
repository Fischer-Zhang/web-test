// What the site as a whole is called: on the login page, at the top of every
// page, and in the browser tab until a function is opened. Written once, as the
// <title> in index.html. The router loads this file, so the title is read before
// any function has put its own name there.
export const SITE_NAME = document.title;
