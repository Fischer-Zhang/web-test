// Same as MIN_PASSWORD_LENGTH in backend/app/core/constants.py, which has the
// last word; checked here as well so that nothing is sent in vain.
export const MIN_PASSWORD_LENGTH = 8;

export interface PasswordForm {
  current: string;
  next: string;
  repeated: string;
}

/** What is wrong with the form, box by box; an empty text for what is fine. */
export function passwordProblems(form: PasswordForm): PasswordForm {
  const problems: PasswordForm = { current: "", next: "", repeated: "" };
  if (form.current === "") problems.current = "請輸入目前的密碼";
  if (form.next.length < MIN_PASSWORD_LENGTH) problems.next = `新密碼至少要 ${MIN_PASSWORD_LENGTH} 個字`;
  else if (form.next === form.current) problems.next = "新密碼不可以和目前的密碼相同";
  if (form.repeated !== form.next) problems.repeated = "兩次輸入的新密碼不一樣";
  return problems;
}
