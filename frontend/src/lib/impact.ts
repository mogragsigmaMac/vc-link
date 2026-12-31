import type { ImpactFlag } from "../api/types";

/** Why the flag was raised. */
export const impactReason = (flag: ImpactFlag): string =>
  flag.source.kind === "revision"
    ? `${flag.source.code}「${flag.source.title}」更新到 v${flag.source.to_version ?? "?"}`
    : `反馈 ${flag.source.code}「${flag.source.title}」会带来上游修订`;

/** How an acknowledged flag was settled. */
export function impactOutcome(flag: ImpactFlag): string {
  if (flag.closed_automatically) return "来源已关闭，系统自动确认";
  const note = flag.resolution_reason ? `：${flag.resolution_reason}` : "";
  return flag.resolution === "linked_tasks"
    ? `由 ${flag.tasks.join("、")} 完成改动${note}`
    : `不需要改代码${note}`;
}
