import assert from "node:assert/strict";
import { test } from "node:test";

import {
  formatText,
  formatTextWithEvidenceReferences,
  renderDraft,
  renderPictures,
  webUrl,
} from "../src/render-utils.ts";
import { newQueryId, progressText } from "../src/progress.ts";
import {
  ageText,
  answerText,
  publishedText,
  savedResponse,
  sourcesByUse,
  trustSummary,
  trustWarnings,
} from "../src/trust.ts";

const source = (rank: number, more = {}) => ({
  rank, title: `Page ${rank}`, snippet: "text", url: `https://site${rank}.test/`, ...more,
});

const response = (more = {}): any => ({
  ok: true, mode: "integrated", query: "q", session: "s", workspace: null,
  answer: "Pecan [2].", evidence: { results: [source(1), source(2)] }, accounting: null,
  intent: { route: "retrieve", reason: "" }, elapsed_ms: 1, error: null,
  retrieval: { status: "used", reason: null, web_status: "cached", fetched_at: "2026-12-28T10:00:00+00:00", warnings: [] },
  ...more,
});

test("progress in words", () => {
  assert.equal(progressText(null), "Working...");
  assert.equal(progressText({ stage: "search", sources: 0, draft: "" }), "Searching the web...");
  assert.equal(progressText({ stage: "answer", sources: 1, draft: "" }), "Writing an answer from 1 source...");
  assert.equal(progressText({ stage: "answer", sources: 0, draft: "" }), "Writing an answer...");
  assert.match(newQueryId(), /^[0-9a-f]{32}$/);
});

test("lists, nested lists and paragraphs", () => {
  assert.equal(formatText("Hi:\n\n- a\n- **b**\n\nBye"), "<p>Hi:</p><ul><li>a</li><li><strong>b</strong></li></ul><p>Bye</p>");
  assert.equal(formatText("- a\n  - b\n- c"), "<ul><li>a<ul><li>b</li></ul></li><li>c</li></ul>");
  assert.equal(formatText("1. a\n\n3. c"), '<ol><li value="1">a</li><li value="3">c</li></ol>');
  assert.equal(formatText("- a\n1. b"), '<ul><li>a</li></ul><ol><li value="1">b</li></ol>');
  assert.equal(formatText("a\nb"), "<p>a<br>b</p>");
});

test("page text cannot add markup", () => {
  assert.equal(formatText("<img src=x> `<b>`"), "<p>&lt;img src=x&gt; <code>&lt;b&gt;</code></p>");
  assert.equal(webUrl("javascript:alert(1)"), null);
  const html = formatTextWithEvidenceReferences("[1]", [source(1, { url: "javascript:alert(1)" })]);
  assert.equal(html, "<p>[1]</p>");
});

test("pictures come from Wikimedia only, with maker and license", () => {
  const picture = {
    title: "Abacus", file: 'An "abacus"', maker: "A <b>", license: "CC0", width: 400, height: 282,
    image: "https://thumb.wikimedia.org/a.png", page: "https://commons.wikimedia.org/wiki/File:A.png",
  };
  const html = renderPictures([picture, { ...picture, image: "https://evil.test/a.png" }, { ...picture, page: "javascript:alert(1)" }]);
  assert.equal(html.match(/<img /g)?.length, 1);
  assert.match(html, /alt="An &quot;abacus&quot;" width="400" height="282"/);
  assert.match(html, /A &lt;b&gt;, CC0/);
  assert.equal(renderPictures([]), "");
  const saved = savedResponse({ role: "assistant", content: "x", details: { sources: [], pictures: [picture] } }, "s");
  assert.equal(saved?.evidence?.pictures?.length, 1);
  assert.equal(trustSummary(saved!, new Date()), "Free pictures from Wikipedia");
});

test("source numbers are links, except in code", () => {
  const html = formatTextWithEvidenceReferences("- x [1] `a[1]`\n```\nb[1]\n```", [source(1)]);
  assert.equal(html.match(/<a /g)?.length, 1);
  assert.match(html, /<code>a\[1\]<\/code>/);
  assert.match(html, /<pre class="code"><code>b\[1\]<\/code><\/pre>/);
});

test("what the reader is told about the sources", () => {
  const now = new Date("2026-12-28T12:30:00Z");
  assert.equal(trustSummary(response(), now), "2 sources · 1 cited · searched 2 hours ago");
  assert.deepEqual(sourcesByUse(response()).uncited.map((item) => item.rank), [1]);
  assert.deepEqual(trustWarnings(response()), []);
  assert.match(trustWarnings(response({ answer: "Pecan." }))[0], /cites none/);

  const none = { evidence: { results: [] }, answer: "x" };
  assert.match(trustSummary(response({ ...none, retrieval: { status: "no_results", reason: null } }), now), /own knowledge/);
  assert.match(trustSummary(response({ ...none, retrieval: { status: "no_results", reason: null, web_status: "zero_results" } }), now), /No web sources/);
  assert.equal(trustSummary(response({ ...none, retrieval: null, intent: { route: "about_app", reason: "" } }), now), "");

  const old = response({ retrieval: { status: "used", reason: null, web_status: "stale", searched_for: "franchise", warnings: ["w"] } });
  assert.equal(trustWarnings(old).length, 3);
  assert.match(answerText(response({ answer: null, retrieval: { status: "insufficient_context", reason: null } })), /Open the session/);
});

test("numbers in code are not citations", () => {
  const { cited } = sourcesByUse(response({ answer: "x [2] `a[1]`\n```\nb[1]\n```" }));
  assert.deepEqual(cited.map((item) => item.rank), [2]);
});

test("dates and ages", () => {
  const now = new Date("2026-12-28T12:00:00Z");
  assert.equal(ageText("2026-12-28T11:59:30Z", now), "just now");
  assert.equal(ageText("2026-12-28T11:00:00Z", now), "1 hour ago");
  assert.equal(ageText("2026-12-20T12:00:00Z", now), "8 days ago");
  assert.equal(ageText("bad", now), "");
  assert.equal(publishedText(source(1, { published: "2017-11-10" })), "10 Nov 2017");
  assert.equal(publishedText(source(1)), "date unknown");
});

test("a saved answer is shown like a new one", () => {
  const now = new Date("2026-12-30T10:00:00Z");
  const message = (details: any): any => ({ role: "assistant", content: "Pecan [2].", details });
  const saved = savedResponse(message({ sources: [source(1), source(2)], route: "retrieve", web: { status: "cached", fetched_at: "2026-12-28T10:00:00+00:00" } }), "s")!;
  assert.equal(trustSummary(saved, now), "2 sources · 1 cited · searched 2 days ago");

  const own = (details: any) => trustSummary(savedResponse(message(details), "s")!, now);
  assert.match(own({ sources: [], route: "model_knowledge" }), /own knowledge/);
  assert.match(own({ sources: [], route: "retrieve", web: { status: "zero_results" } }), /No web sources/);
  assert.equal(own({ sources: [], route: "about_app" }), "");
  assert.equal(own({ sources: [], route: "needs_clarification" }), "");
  assert.equal(savedResponse(message(undefined), "s"), null);

  const followUp = savedResponse(message({ sources: [source(2)], understood_as: "how long did the parrot live?" }), "s")!;
  assert.deepEqual(trustWarnings(followUp), ["Understood as: how long did the parrot live?"]);
});

test("a draft is marked as one, and its text is not run as a page", () => {
  const html = renderDraft("Nixon <img src=x onerror=alert(1)> **was");
  assert.match(html, /Draft\./);
  assert.ok(!html.includes("<img"));
});
