import type { ArtifactKind, RoutedCategory } from "../../api/types";

/** What each category can point at. The server refuses other kinds. */
export const TARGET_KINDS: Record<RoutedCategory, ArtifactKind[]> = {
  prd_design: ["prd_item", "ui_spec"],
  code_impl: ["system_design", "dev_task"],
};

export const TARGET_LABEL: Record<RoutedCategory, string> = {
  prd_design: "需要修订的条目",
  code_impl: "受影响的设计或任务",
};

/** Both ways out of triage, named by where the work goes next. */
export const ROUTES: { category: RoutedCategory; title: string; effect: string }[] = [
  {
    category: "prd_design",
    title: "PRD / 设计缺陷 → 回流产品修订",
    effect: "目标改为待修订，下游的设计、任务和用例收到影响标记。",
  },
  {
    category: "code_impl",
    title: "代码实现缺陷 → 生成研发任务",
    effect: "为研发生成修复任务，不影响 PRD 与 UI 规范。",
  },
];
