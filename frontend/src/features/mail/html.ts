// Mail content is written by strangers. It is either shown in a script-less iframe
// (frameDocument) or reduced to plain formatting before it enters this page (sanitizeHtml).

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

export function hasRemoteImages(html: string) {
  return /<img[^>]+src\s*=\s*["']?\s*https?:|url\(\s*["']?https?:/i.test(html);
}

export function frameDocument(body: string, showImages: boolean) {
  const images = showImages ? "data: https:" : "data:";
  return `<!doctype html><html><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src ${images}">
<meta name="referrer" content="no-referrer"><base target="_blank">
<style>html,body{margin:0;padding:0}body{font:13px/1.55 Arial,sans-serif;color:#202124;overflow-wrap:anywhere}img{max-width:100%;height:auto}pre{white-space:pre-wrap}blockquote{margin:0 0 0 8px;padding-left:12px;border-left:2px solid #dadce0;color:#5f6368}</style>
</head><body>${body}</body></html>`;
}
