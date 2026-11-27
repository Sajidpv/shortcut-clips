import type { Seo } from "./types";

export const selectedTitle = (s: Seo) => s.titles[s.selected_title]?.text ?? s.titles[0]?.text ?? "";
export const wordCount = (t: string) => (t.trim() ? t.trim().split(/\s+/).length : 0);
export const hashtagsText = (s: Seo) => s.hashtags.join(" ");
export const tagsText = (s: Seo) => s.keywords.join(", ");
export const allText = (s: Seo) => `${selectedTitle(s)}\n\n${s.description}\n\nHashtags:\n${hashtagsText(s)}\n\nTags:\n${tagsText(s)}\n`;

export function downloadTxt(name: string, s: Seo) {
  const url = URL.createObjectURL(new Blob([allText(s)], { type: "text/plain" }));
  const a = document.createElement("a");
  a.href = url; a.download = `${name.replace(/[^\w-]+/g, "_").slice(0, 50) || "seo"}.txt`; a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
