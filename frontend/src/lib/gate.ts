import type { UnmetCondition } from "../api/types";

/** What still blocks `fixed`, in the words of the person who has to clear it. */
export function describeUnmet({ condition, code }: UnmetCondition): {
  title: string;
  next: string;
} {
  switch (condition) {
    case "target_revised":
      return { title: `${code} 还没有修订`, next: "修订内容并保存，让版本号增加。" };
    case "target_ready":
      return { title: `${code} 还没有回到就绪`, next: "修订完成后，把状态改为就绪。" };
    case "impact_acknowledged":
      return { title: `${code} 还没有确认`, next: "由负责该条目的角色确认影响。" };
    case "task_finished":
      return code.startsWith("FB")
        ? { title: `${code} 还没有关联修复任务`, next: "新建一个处理该反馈的任务。" }
        : { title: `${code} 还没有完成`, next: "完成任务，把状态改为已完成。" };
    default:
      return { title: `${code}：${condition}`, next: "" };
  }
}
