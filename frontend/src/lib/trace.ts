import type { ArtifactKind, TraceRel } from "../api/types";
import { ARTIFACT_KINDS } from "./routes";

/** The relation the chain normally uses between two kinds, whichever end is given first. */
export function defaultRel(one: ArtifactKind, other: ArtifactKind): TraceRel {
  const [, lower] = [one, other].sort(
    (a, b) => ARTIFACT_KINDS.indexOf(a) - ARTIFACT_KINDS.indexOf(b),
  );
  switch (lower) {
    case "raw_requirement":
    case "prd_item":
      return "derives";
    case "ui_spec":
      return "specifies";
    case "system_design":
      return one === "ui_spec" || other === "ui_spec" ? "constrains" : "specifies";
    case "dev_task":
      return "implements";
    case "test_case":
      return "verifies";
    case undefined:
      return "derives";
  }
}

/** The upstream end first, which is how the chain reads. */
export const isUpstream = (one: ArtifactKind, other: ArtifactKind): boolean =>
  ARTIFACT_KINDS.indexOf(one) <= ARTIFACT_KINDS.indexOf(other);

/** Relations that join two artifacts. The rest join test records to feedback. */
export const ARTIFACT_RELS: TraceRel[] = [
  "derives",
  "specifies",
  "constrains",
  "designs",
  "implements",
  "verifies",
];
