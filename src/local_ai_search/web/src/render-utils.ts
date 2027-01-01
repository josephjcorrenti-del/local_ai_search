import type { EvidenceResult, Picture } from "./types";

export function escapeHtml(value: string): string {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

export function escapeAttr(value: string): string {
  return escapeHtml(value);
}

/** The address when it is a web page; result pages choose their own text. */
export function webUrl(url: string | undefined): string | null {
  return url && /^https?:\/\//i.test(url) ? url : null;
}

function wikimediaUrl(url: string): string | null {
  return /^https:\/\/[a-z]+\.(wikimedia|wikipedia)\.org\//.test(url) ? url : null;
}

/** Pictures with their maker and license; each opens its page on Wikimedia. */
export function renderPictures(pictures: Picture[]): string {
  const figures = pictures.flatMap((picture) => {
    const image = wikimediaUrl(picture.image);
    const page = wikimediaUrl(picture.page);

    if (!image || !page) {
      return [];
    }

    const size =
      Number(picture.width) > 0 && Number(picture.height) > 0
        ? ` width="${Number(picture.width)}" height="${Number(picture.height)}"`
        : "";
    const credit = [picture.maker, picture.license].filter(Boolean).join(", ");

    return `
      <figure class="picture">
        <a href="${escapeAttr(page)}" target="_blank" rel="noopener noreferrer">
          <img src="${escapeAttr(image)}" alt="${escapeAttr(picture.file || picture.title)}"${size} loading="lazy" referrerpolicy="no-referrer">
        </a>
        <figcaption>${escapeHtml(picture.title)}<small>${escapeHtml(credit)}</small></figcaption>
      </figure>
    `;
  });

  return figures.length > 0
    ? `<div class="pictures">${figures.join("")}</div>`
    : "";
}

type Inline = (escaped: string) => string;

/** Bold and `code`; `references` runs on the text outside the code. */
function formatInline(value: string, references: Inline): string {
  return escapeHtml(value)
    .split(/(`[^`]+`)/)
    .map((part) =>
      /^`[^`]+`$/.test(part)
        ? `<code>${part.slice(1, -1)}</code>`
        : references(part.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")),
    )
    .join("");
}

const ITEM = /^(\s*)([-*\u2022]|\d{1,3}[.)])\s+(.*)$/;

/** Paragraphs, lists, headings and code blocks, as the chat model writes them. */
export function formatText(
  value: string,
  references: Inline = (text) => text,
): string {
  const inline = (text: string): string => formatInline(text, references);
  const html: string[] = [];
  const lists: { indent: number; tag: string }[] = [];
  let paragraph: string[] = [];
  let code: string[] | null = null;

  function endParagraph(): void {
    if (paragraph.length > 0) {
      html.push(`<p>${paragraph.map(inline).join("<br>")}</p>`);
      paragraph = [];
    }
  }

  function endLists(indent = -1): void {
    while (lists.length > 0 && lists[lists.length - 1].indent > indent) {
      html.push(`</li></${lists.pop()?.tag}>`);
    }
  }

  for (const line of value.split("\n")) {
    if (line.trim().startsWith("```")) {
      if (code) {
        html.push(`<pre class="code"><code>${escapeHtml(code.join("\n"))}</code></pre>`);
        code = null;
      } else {
        endParagraph();
        endLists();
        code = [];
      }
      continue;
    }

    if (code) {
      code.push(line);
      continue;
    }

    const item = ITEM.exec(line);

    if (item) {
      endParagraph();
      const indent = item[1].length;
      const numbered = /\d/.test(item[2]);
      const tag = numbered ? "ol" : "ul";
      endLists(indent);
      const last = lists[lists.length - 1];

      if (last && last.indent === indent && last.tag === tag) {
        html.push("</li>");
      } else {
        if (last && last.indent === indent) {
          endLists(indent - 1);
        }
        html.push(`<${tag}>`);
        lists.push({ indent, tag });
      }

      // The number as written: a list may be interrupted, or skip one.
      const number = numbered ? ` value="${parseInt(item[2], 10)}"` : "";
      html.push(`<li${number}>${inline(item[3])}`);
      continue;
    }

    if (!line.trim()) {
      endParagraph();
      continue;
    }

    if (lists.length > 0 && /^\s/.test(line)) {
      html.push(`<br>${inline(line.trim())}`);
      continue;
    }

    endLists();
    const heading = /^#{1,6}\s+(.*)$/.exec(line);

    if (heading) {
      endParagraph();
      html.push(`<p><strong>${inline(heading[1].replaceAll("**", ""))}</strong></p>`);
    } else {
      paragraph.push(line);
    }
  }

  if (code) {
    html.push(`<pre class="code"><code>${escapeHtml(code.join("\n"))}</code></pre>`);
  }

  endParagraph();
  endLists();
  return html.join("");
}

export function formatTextWithEvidenceReferences(
  value: string,
  evidence: EvidenceResult[],
): string {
  const urls = new Map(evidence.map((source) => [source.rank, webUrl(source.url)]));

  return formatText(value, (text) =>
    text.replace(/\[(\d+)\]/g, (reference, rankText: string) => {
      const url = urls.get(Number(rankText));

      return url
        ? `<a class="evidence-reference" href="${escapeAttr(url)}" target="_blank" rel="noopener noreferrer" aria-label="Open source ${rankText}">${reference}</a>`
        : reference;
    }),
  );
}

/** The answer as far as it is written: nothing in it is checked yet. */
export function renderDraft(draft: string): string {
  return `
    <p class="draft-note">Draft. It may still change when it is checked.</p>
    <div class="answer">${formatText(draft)}</div>
  `;
}
