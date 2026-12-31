import type { RouteLocationRaw } from "vue-router";
import type { ArtifactKind, EntityKind } from "../api/types";

/** Every kind with a page of its own. Evidence is shown on the run or feedback that owns it. */
export type PageKind = Exclude<EntityKind, "evidence">;

export const KIND_PAGE: Record<PageKind, { name: string; title: string; prefix: string }> = {
  raw_requirement: { name: "requirements", title: "原始需求", prefix: "REQ" },
  prd_item: { name: "prds", title: "PRD", prefix: "PRD" },
  ui_spec: { name: "ui-specs", title: "UI 规范", prefix: "UIS" },
  system_design: { name: "designs", title: "系统设计", prefix: "DES" },
  dev_task: { name: "tasks", title: "开发任务", prefix: "TASK" },
  test_case: { name: "test-cases", title: "测试用例", prefix: "TC" },
  test_run: { name: "test-runs", title: "测试运行", prefix: "RUN" },
  test_feedback: { name: "feedback", title: "测试反馈", prefix: "FB" },
  impact_flag: { name: "impact", title: "影响标记", prefix: "IMP" },
};

export const ARTIFACT_KINDS: ArtifactKind[] = [
  "raw_requirement",
  "prd_item",
  "ui_spec",
  "system_design",
  "dev_task",
  "test_case",
];

export const isArtifactKind = (kind: EntityKind): kind is ArtifactKind =>
  ARTIFACT_KINDS.some((item) => item === kind);

/** Open an item's page with its detail drawer showing. */
export const itemRoute = (project: string, kind: PageKind, code: string): RouteLocationRaw => ({
  name: KIND_PAGE[kind].name,
  params: { project },
  query: { ref: code },
});

const KIND_BY_PREFIX = new Map(
  (Object.keys(KIND_PAGE) as PageKind[]).map((kind) => [KIND_PAGE[kind].prefix, kind]),
);

/** Route for a bare code such as TASK-021, which is all a gate condition carries. */
export function codeRoute(project: string, code: string): RouteLocationRaw | null {
  const kind = KIND_BY_PREFIX.get(code.split("-")[0] ?? "");
  return kind === undefined ? null : itemRoute(project, kind, code);
}
