import type { Artifact, ArtifactKind, ArtifactRow } from "../../api/types";
import type { Column } from "../../components/DataTable.vue";
import type { Fact } from "../../components/FactList.vue";
import { formatTime } from "../../lib/format";
import { DESIGN_KIND, statusOf } from "../../lib/labels";
import { itemRoute } from "../../lib/routes";

interface Module {
  description: string;
  create: string;
  /** What to tell someone looking at an empty list. */
  empty: string;
  /** The column and filter that only this kind has. */
  facet: { key: string; title: string; width: number; value: (row: ArtifactRow) => string } | null;
  bodyTitle: string;
}

export const MODULES: Record<ArtifactKind, Module> = {
  raw_requirement: {
    description: "用户与业务方的原话。每条 PRD 都应能追溯到这里。",
    create: "新建需求",
    empty: "先记录一条原始需求，再由它派生 PRD。",
    facet: { key: "source", title: "来源", width: 140, value: (row) => row.source || "未注明" },
    bodyTitle: "需求内容",
  },
  prd_item: {
    description: "产品定义与验收标准。更新后，下游设计、任务和用例会收到影响标记。",
    create: "新建 PRD",
    empty: "把原始需求整理成可验收的 PRD，再交给研发设计。",
    facet: null,
    bodyTitle: "背景与说明",
  },
  ui_spec: {
    description: "附属于 PRD 的界面规范与示例图，由产品维护。",
    create: "新建 UI 规范",
    empty: "为一条 PRD 写明界面规范，并上传示例图。",
    facet: { key: "prd", title: "所属 PRD", width: 110, value: (row) => row.prd ?? "" },
    bodyTitle: "规范内容",
  },
  system_design: {
    description: "架构、模块、接口、数据模型，以及 UI 规范到前端 Design Token 的映射。",
    create: "新建设计",
    empty: "依据已就绪的 PRD 与 UI 规范编写系统设计。",
    facet: {
      key: "design_kind",
      title: "类型",
      width: 150,
      value: (row) => (row.design_kind ? DESIGN_KIND[row.design_kind] : ""),
    },
    bodyTitle: "设计内容",
  },
  dev_task: {
    description: "研发要完成的工作。代码缺陷反馈分流后，也会在这里生成修复任务。",
    create: "新建任务",
    empty: "把系统设计拆成任务，并指派给研发。",
    facet: {
      key: "assignee",
      title: "负责人",
      width: 100,
      value: (row) => row.assignee ?? "未指派",
    },
    bodyTitle: "任务说明",
  },
  test_case: {
    description: "验证 PRD 与 UI 规范的用例。通过结果只能来自带证据的测试运行。",
    create: "新建用例",
    empty: "为 PRD 的验收标准编写用例，然后在构建上运行。",
    facet: {
      key: "last_result",
      title: "最近结果",
      width: 100,
      value: (row) => (row.last_result ? statusOf(row.last_result).label : ""),
    },
    bodyTitle: "用例说明",
  },
};

export function artifactColumns(kind: ArtifactKind): Column<ArtifactRow>[] {
  const { facet } = MODULES[kind];
  return [
    { key: "code", title: "编号", width: 104, compare: (a, b) => a.code.localeCompare(b.code) },
    { key: "title", title: "标题" },
    {
      key: "status",
      title: "状态",
      width: 92,
      compare: (a, b) => a.status.localeCompare(b.status),
    },
    ...(facet === null
      ? []
      : [
          {
            key: "facet",
            title: facet.title,
            width: facet.width,
            secondary: true,
            compare: (a: ArtifactRow, b: ArtifactRow) =>
              facet.value(a).localeCompare(facet.value(b), "zh-CN"),
          },
        ]),
    { key: "trace", title: "溯源", width: 250, secondary: true },
    {
      key: "updated_at",
      title: "更新时间",
      width: 150,
      compare: (a, b) => a.updated_at.localeCompare(b.updated_at),
    },
  ];
}

export function artifactFacts(project: string, artifact: Artifact): Fact[] {
  const facts: Fact[] = [
    { label: "版本", value: `v${artifact.version}` },
    { label: "更新时间", value: formatTime(artifact.updated_at) },
  ];
  switch (artifact.kind) {
    case "raw_requirement":
      facts.push({ label: "来源", value: artifact.source || "未注明" });
      break;
    case "ui_spec":
      facts.push({
        label: "所属 PRD",
        value: artifact.prd,
        to: itemRoute(project, "prd_item", artifact.prd),
      });
      break;
    case "system_design":
      facts.push({ label: "类型", value: DESIGN_KIND[artifact.design_kind] });
      break;
    case "dev_task":
      facts.push(
        { label: "负责人", value: artifact.assignee ?? "未指派" },
        { label: "来源", value: artifact.origin === "feedback" ? "测试反馈" : "计划" },
      );
      break;
    case "test_case":
      facts.push(
        { label: "最近结果", value: statusOf(artifact.last_result).label },
        { label: "最近运行", value: artifact.last_run ?? "尚未运行" },
      );
      break;
    case "prd_item":
      break;
  }
  return facts;
}
