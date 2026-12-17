const TITLE_MAX_CHARS = 40;

/**
 * Same rule as the backend's make_title (backend/app/api/routes/chat.py), so a
 * new chat's sidebar row shows its final title before the server answers:
 * whitespace collapsed, cut to about 40 characters on a word boundary, with an
 * ellipsis when shortened.
 */
export function makeTitle(message: string): string {
  const text = message.split(/\s+/).filter(Boolean).join(" ");
  if (!text) return "New chat";
  if (text.length <= TITLE_MAX_CHARS) return text;
  const cut = text.slice(0, TITLE_MAX_CHARS + 1);
  const space = cut.lastIndexOf(" ");
  const head = space >= TITLE_MAX_CHARS / 2 ? cut.slice(0, space) : text.slice(0, TITLE_MAX_CHARS);
  return head.replace(/[ .,;:!?-]+$/, "") + "…";
}
