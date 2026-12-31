import type { ArtifactKind, FeedbackSummary, ImpactFlag, Role } from "../api/types";

/**
 * Which controls to show. The server decides what is allowed; this mirrors its role matrix so
 * people are not offered actions that will be refused.
 */
const WRITERS: Record<ArtifactKind | "build" | "qa", Role> = {
  raw_requirement: "pm",
  prd_item: "pm",
  ui_spec: "pm",
  system_design: "dev",
  dev_task: "dev",
  build: "dev",
  test_case: "qa",
  qa: "qa",
};

const acts = (role: Role, owner: Role | null): boolean => role === "admin" || role === owner;

/** `qa` covers evidence, test runs, submitting and routing feedback, and verification. */
export const canWrite = (role: Role, area: keyof typeof WRITERS): boolean =>
  acts(role, WRITERS[area]);

export const canAcknowledge = (role: Role, flag: Pick<ImpactFlag, "owner_role">): boolean =>
  acts(role, flag.owner_role);

/** Whether this role takes the feedback's next step, whichever step that is. */
export const canHandle = (
  role: Role,
  feedback: Pick<FeedbackSummary, "handler_role" | "next_action">,
): boolean => feedback.next_action !== null && acts(role, feedback.handler_role ?? null);
