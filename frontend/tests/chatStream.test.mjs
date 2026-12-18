import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import ts from "typescript";

const source = await readFile(new URL("../lib/chatStream.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext } });
const { readChatEvents } = await import("data:text/javascript;base64," + Buffer.from(outputText).toString("base64"));

function streamFrom(text) {
  const bytes = new TextEncoder().encode(text);
  return new ReadableStream({
    start(controller) {
      for (const byte of bytes) controller.enqueue(Uint8Array.of(byte));
      controller.close();
    },
  });
}

test("handles chunked UTF-8 and CRLF events", async () => {
  const stream = streamFrom('event: delta\r\ndata: {"text":"bằng chứng"}\r\n\r\nevent: done\ndata: {"answer":"x"}');
  const events = [];
  for await (const event of readChatEvents(stream)) events.push(event);
  assert.deepEqual(events, [
    { type: "delta", data: { text: "bằng chứng" } },
    { type: "done", data: { answer: "x" } },
  ]);
  assert.equal(stream.locked, false);
});

test("skips malformed frames and reads multiline payloads", async () => {
  const events = [];
  for await (const event of readChatEvents(streamFrom('event: delta\ndata: malformed\n\nevent: error\ndata: {\ndata: "message":"busy"}\n\n'))) {
    events.push(event);
  }
  assert.deepEqual(events, [{ type: "error", data: { message: "busy" } }]);
});

const navSource = await readFile(new URL("../lib/chatNavigation.ts", import.meta.url), "utf8");
const built = ts.transpileModule(navSource, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ESNext } });
const { automaticNavigation, selectedLines } = await import("data:text/javascript;base64," + Buffer.from(built.outputText).toString("base64"));

test("only explicit, internal, validated website actions move the user", () => {
  const send = (target, extra={}) => automaticNavigation({intent:"website", auto_navigate:true,
    navigation_action:{kind:"page",target}, ...extra}, "r1");
  assert.equal(send("code").href, "/repos/r1?tab=code");
  assert.equal(send("guide").href, "/guide#guide-steps-heading");
  for (const target of ["https://example.org", "constructor", "__proto__", "login"]) assert.equal(send(target), undefined);
  assert.equal(send("guide", {auto_navigate:false}), undefined);
  assert.equal(send("code", {intent:"project"}), undefined);
  assert.equal(automaticNavigation({intent:"website", auto_navigate:true, navigation_action:{kind:"page",target:"code"}}), undefined);
});

test("source actions cannot switch snapshots or projects", () => {
  const sha = "1".repeat(40);
  const event = {intent:"website",auto_navigate:true,navigation_action:{kind:"source",repository_id:"r",path:"main.py",commit_sha:sha,line_start:1,line_end:3}};
  assert.equal(automaticNavigation(event,"r",sha).source.line_end,3);
  assert.equal(automaticNavigation(event,"r","2".repeat(40)),undefined);
  assert.equal(automaticNavigation(event,"other",sha),undefined);
});

test("source selection maps the reader range to inclusive lines", () => {
  assert.deepEqual(selectedLines("1  a\n2  ", "foo\n3  bar\n"),{line_start:2,line_end:3});
  assert.deepEqual(selectedLines("  ", "return"),{line_start:1,line_end:1});
  assert.equal(selectedLines("", " "), undefined);
});
