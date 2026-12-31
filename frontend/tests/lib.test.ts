import { describe, expect, it } from "vitest";
import { parseUnifiedDiff } from "../src/lib/diff";
import { describeUnmet } from "../src/lib/gate";
import { renderMarkdown } from "../src/lib/markdown";
import { canAcknowledge, canHandle, canWrite } from "../src/lib/permissions";
import { codeRoute } from "../src/lib/routes";
import { defaultRel, isUpstream } from "../src/lib/trace";

describe("parseUnifiedDiff", () => {
  it("numbers both sides and keeps content that looks like a file header", () => {
    const diff = ["--- v1", "+++ v2", "@@ -3,3 +3,3 @@", " same", "--- old", "+++ new", " end"];
    expect(parseUnifiedDiff(diff.join("\n"))).toEqual([
      { type: "hunk", text: "@@ -3,3 +3,3 @@", oldNumber: null, newNumber: null },
      { type: "context", text: "same", oldNumber: 3, newNumber: 3 },
      { type: "removed", text: "-- old", oldNumber: 4, newNumber: null },
      { type: "added", text: "++ new", oldNumber: null, newNumber: 4 },
      { type: "context", text: "end", oldNumber: 5, newNumber: 5 },
    ]);
  });

  it("has no lines for identical versions", () => {
    expect(parseUnifiedDiff("")).toEqual([]);
  });
});

describe("renderMarkdown", () => {
  it("does not run HTML or script links from item text", () => {
    const html = renderMarkdown("<img src=x onerror=alert(1)>\n\n[x](javascript:alert(1))");
    expect(html).not.toContain("<img");
    expect(html).not.toContain("href");
  });

  it("opens links in a new tab without handing over the page", () => {
    expect(renderMarkdown("[doc](https://example.com)")).toContain(
      'target="_blank" rel="noopener noreferrer"',
    );
  });
});

describe("permissions", () => {
  it("gives each area to its role and to admins", () => {
    expect(canWrite("pm", "prd_item")).toBe(true);
    expect(canWrite("dev", "prd_item")).toBe(false);
    expect(canWrite("qa", "qa")).toBe(true);
    expect(canWrite("pm", "qa")).toBe(false);
    expect(canWrite("admin", "build")).toBe(true);
    expect(canAcknowledge("dev", { owner_role: "dev" })).toBe(true);
    expect(canAcknowledge("pm", { owner_role: "dev" })).toBe(false);
  });

  it("offers nothing on closed feedback, even to admins", () => {
    expect(canHandle("admin", { handler_role: null, next_action: null })).toBe(false);
  });
});

describe("trace links", () => {
  it("picks the relation from the downstream item, whichever end is given first", () => {
    expect(defaultRel("prd_item", "raw_requirement")).toBe("derives");
    expect(defaultRel("dev_task", "system_design")).toBe("implements");
    expect(defaultRel("prd_item", "test_case")).toBe("verifies");
    expect(isUpstream("prd_item", "dev_task")).toBe(true);
    expect(isUpstream("dev_task", "prd_item")).toBe(false);
  });

  it("routes a bare code to its page", () => {
    expect(codeRoute("VCL", "TASK-021")).toEqual({
      name: "tasks",
      params: { project: "VCL" },
      query: { ref: "TASK-021" },
    });
    expect(codeRoute("VCL", "EV-001")).toBeNull();
  });
});

describe("describeUnmet", () => {
  it.each([
    ["target_revised", "PRD-007", "PRD-007 还没有修订"],
    ["target_ready", "PRD-007", "PRD-007 还没有回到就绪"],
    ["impact_acknowledged", "IMP-001", "IMP-001 还没有确认"],
    ["task_finished", "TASK-021", "TASK-021 还没有完成"],
    ["task_finished", "FB-001", "FB-001 还没有关联修复任务"],
  ] as const)("explains %s on %s", (condition, code, title) => {
    expect(describeUnmet({ condition, code, reason: "" }).title).toBe(title);
  });
});
