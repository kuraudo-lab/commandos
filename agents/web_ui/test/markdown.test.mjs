import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import ts from "typescript";

const source = readFileSync(new URL("../src/markdown.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, {
  compilerOptions: {
    module: ts.ModuleKind.ES2020,
    target: ts.ScriptTarget.ES2020,
  },
});
const { commentsForAnchor, parseMarkdownBlocks } = await import(
  `data:text/javascript;base64,${Buffer.from(outputText).toString("base64")}`
);

test("parses numbered lists as ordered list blocks instead of merged paragraphs", () => {
  const blocks = parseMarkdownBlocks(`# Runbook

1. Check frontend endpoints.
2. Patch the selector.

Done.`);

  assert.deepEqual(blocks, [
    { type: "heading", level: 1, text: "Runbook" },
    {
      type: "list",
      ordered: true,
      items: ["Check frontend endpoints.", "Patch the selector."],
    },
    { type: "paragraph", text: "Done." },
  ]);
});

test("matches comments to a rendered line anchor", () => {
  const comments = [
    { anchor: "Patch the selector.", text: "Needs command details." },
    { anchor: "Recovery Steps", text: "Heading comment." },
  ];

  assert.deepEqual(commentsForAnchor(comments, "Patch the selector."), [comments[0]]);
});
