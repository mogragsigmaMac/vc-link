import type {
  ArtifactKind,
  Baseline,
  Channel,
  DesignKind,
  EntityKind,
  EvidenceKind,
  FeedbackCategory,
  Role,
  Severity,
  StatusValue,
  TraceRel,
} from "../api/types";

export type Tone = "neutral" | "info" | "success" | "warning" | "danger";

/** Color appears only where a status needs it, so most tags stay neutral. */
export const STATUS: Record<StatusValue, { label: string; tone: Tone }> = {
  captured: { label: "已收集", tone: "neutral" },
  accepted: { label: "已采纳", tone: "success" },
  rejected: { label: "已驳回", tone: "neutral" },
  superseded: { label: "已取代", tone: "neutral" },
  draft: { label: "草稿", tone: "neutral" },
  ready: { label: "就绪", tone: "success" },
  needs_revision: { label: "待修订", tone: "warning" },
  approved: { label: "已批准", tone: "success" },
  todo: { label: "待办", tone: "neutral" },
  in_progress: { label: "进行中", tone: "info" },
  blocked: { label: "受阻", tone: "warning" },
  in_review: { label: "评审中", tone: "info" },
  done: { label: "已完成", tone: "success" },
  cancelled: { label: "已取消", tone: "neutral" },
  deprecated: { label: "已废弃", tone: "neutral" },
  untested: { label: "未测试", tone: "neutral" },
  passed: { label: "通过", tone: "success" },
  failed: { label: "失败", tone: "danger" },
  submitted: { label: "待分流", tone: "info" },
  routed_pm: { label: "待产品处理", tone: "warning" },
  routed_dev: { label: "待研发处理", tone: "warning" },
  fixed: { label: "待复验", tone: "info" },
  verified: { label: "已验证", tone: "success" },
  reopened: { label: "已重开", tone: "danger" },
  duplicate: { label: "重复", tone: "neutral" },
  active: { label: "启用", tone: "success" },
  archived: { label: "已归档", tone: "neutral" },
  disabled: { label: "已停用", tone: "neutral" },
};

export function statusOf(value: string): { label: string; tone: Tone } {
  return value in STATUS ? STATUS[value as StatusValue] : { label: value, tone: "neutral" };
}

export const KIND: Record<EntityKind, string> = {
  raw_requirement: "原始需求",
  prd_item: "PRD",
  ui_spec: "UI 规范",
  system_design: "系统设计",
  dev_task: "开发任务",
  test_case: "测试用例",
  test_run: "测试运行",
  test_feedback: "测试反馈",
  evidence: "证据",
  impact_flag: "影响标记",
};

export const STATUSES: Record<ArtifactKind, StatusValue[]> = {
  raw_requirement: ["captured", "accepted", "rejected", "superseded"],
  prd_item: ["draft", "ready", "needs_revision", "superseded"],
  ui_spec: ["draft", "ready", "needs_revision", "superseded"],
  system_design: ["draft", "approved", "needs_revision", "superseded"],
  dev_task: ["todo", "in_progress", "blocked", "in_review", "done", "cancelled"],
  test_case: ["draft", "ready", "deprecated"],
};

export const ROLE: Record<Role, string> = { admin: "超管", pm: "产品", dev: "研发", qa: "测试" };

export const DESIGN_KIND: Record<DesignKind, string> = {
  architecture: "架构",
  module: "模块",
  api_contract: "接口契约",
  data_model: "数据模型",
  ui_token_mapping: "Design Token 映射",
};

export const REL: Record<TraceRel, string> = {
  derives: "派生",
  specifies: "规定",
  constrains: "约束",
  designs: "设计",
  implements: "实现",
  verifies: "验证",
  reports: "报告",
  addresses: "处理",
};

export const CATEGORY: Record<FeedbackCategory, string> = {
  unclassified: "未判定",
  prd_design: "PRD / 设计缺陷",
  code_impl: "代码实现缺陷",
};

export const SEVERITY: Record<Severity, { label: string; tone: Tone }> = {
  high: { label: "高", tone: "danger" },
  medium: { label: "中", tone: "warning" },
  low: { label: "低", tone: "neutral" },
};

export const BASELINE: Record<Baseline, string> = { new: "本版新增", pre_existing: "历史遗留" };

export const CHANNEL: Record<Channel, string> = { web: "Web", mcp: "MCP", cli: "CLI" };

export const EVIDENCE_KIND: Record<EvidenceKind, string> = {
  screenshot: "截图",
  log: "日志",
  recording: "录屏",
  output: "输出",
};
