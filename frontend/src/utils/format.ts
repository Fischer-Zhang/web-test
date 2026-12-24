/**
 * Shared display formatting for the tables.
 *
 * Every page used to call `new Date(v).toLocaleString("zh-TW")`, which gives
 * "2026/12/21 下午12:55:47": a 12-hour clock where 上午12:30 is half past
 * *midnight* (easy to misread in a change log), and a string wide enough that
 * it wrapped onto two lines in every narrow column. A fixed 24-hour layout is
 * unambiguous and always the same width.
 */

const pad2 = (n: number): string => String(n).padStart(2, "0");

// "2026-12-21 13:05:09" (MySQL style, space instead of "T") is not valid ISO
// 8601: Chrome accepts it, Safari answers Invalid Date. Make it ISO first.
const SPACE_SEPARATED = /^(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2})/;

/**
 * "2026/12/21 13:05:09", shown exactly as the clock reading the API sent.
 *
 * The API sends naive ISO strings (no offset); `new Date()` reads those as
 * browser-local time, so the digits come out unchanged -- same as before this
 * helper existed. Which clock those digits are on is the backend's job (all
 * of them are on the database server's), and this function does not shift
 * anything. An empty value gives `fallback`; a string that is not a date is
 * returned as it came, so odd data is shown rather than hidden behind
 * "Invalid Date".
 */
export function formatDateTime(value: string | number | Date | null | undefined, fallback = ""): string {
  if (value === null || value === undefined || value === "") return fallback;
  const d = value instanceof Date ? value : new Date(typeof value === "string" ? value.replace(SPACE_SEPARATED, "$1T$2") : value);
  if (Number.isNaN(d.getTime())) return String(value);
  return (
    `${d.getFullYear()}/${pad2(d.getMonth() + 1)}/${pad2(d.getDate())} ` +
    `${pad2(d.getHours())}:${pad2(d.getMinutes())}:${pad2(d.getSeconds())}`
  );
}

/** "2026-12-21": the day on this computer's calendar, as the API takes it. */
export function isoDate(d: Date = new Date()): string {
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
}
