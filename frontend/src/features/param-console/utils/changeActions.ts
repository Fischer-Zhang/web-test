// What Excel and the web app call the changes they log.

export type TagType = "success" | "primary" | "info" | "danger";

export const ACTION_TAGS: Record<string, TagType> = {
  新增: "success",
  修改: "primary",
  刪除: "danger",
  停用: "info",
  啟用: "success",
};

export const actionTag = (action: string): TagType =>
  Object.hasOwn(ACTION_TAGS, action) ? ACTION_TAGS[action] : "info";
