// Mail content is written by strangers: it is reduced to plain formatting before it enters this page.

const ALLOWED_TAGS = new Set(["A", "B", "BLOCKQUOTE", "BR", "DIV", "EM", "H1", "H2", "H3", "I", "LI", "OL", "P", "PRE", "S", "SPAN", "STRONG", "U", "UL"]);
const DROPPED_TAGS = new Set(["SCRIPT", "STYLE", "TITLE", "HEAD", "TEMPLATE", "NOSCRIPT"]);

export function escapeHtml(value: string) {
  return value.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

export function textToHtml(value: string) {
  return escapeHtml(value).replace(/\r?\n/g, "<br>");
}

export function sanitizeHtml(html: string): string {
  const source = new DOMParser().parseFromString(html, "text/html");
  const clean = (node: Node): string => {
    if (node.nodeType === Node.TEXT_NODE) return escapeHtml(node.textContent ?? "");
    if (!(node instanceof Element) || DROPPED_TAGS.has(node.tagName)) return "";
    const children = Array.from(node.childNodes).map(clean).join("");
    if (!ALLOWED_TAGS.has(node.tagName)) return children;
    const tag = node.tagName.toLowerCase();
    if (tag === "br") return "<br>";
    const href = node.getAttribute("href") ?? "";
    const link = tag === "a" && /^(https?:|mailto:)/i.test(href) ? ` href="${escapeHtml(href)}"` : "";
    return `<${tag}${link}>${children}</${tag}>`;
  };
  return Array.from(source.body.childNodes).map(clean).join("");
}
