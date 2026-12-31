import type { Artifact, ArtifactKind, ArtifactUpsert, DesignKind, StatusValue } from "../../api/types";

/** What the form edits. Fields of other kinds stay empty and are never sent. */
export interface Draft {
  title: string;
  status: StatusValue | undefined;
  body_md: string;
  source: string;
  acceptance_md: string;
  prd: string[];
  design_kind: DesignKind;
  assignee: string | undefined;
  steps_md: string;
  expected_md: string;
  change_note: string;
}

export const emptyDraft = (): Draft => ({
  title: "",
  status: undefined,
  body_md: "",
  source: "",
  acceptance_md: "",
  prd: [],
  design_kind: "module",
  assignee: undefined,
  steps_md: "",
  expected_md: "",
  change_note: "",
});

export function draftOf(artifact: Artifact): Draft {
  const draft = {
    ...emptyDraft(),
    title: artifact.title,
    status: artifact.status,
    body_md: artifact.body_md,
  };
  switch (artifact.kind) {
    case "raw_requirement":
      return { ...draft, source: artifact.source };
    case "prd_item":
      return { ...draft, acceptance_md: artifact.acceptance_md };
    case "ui_spec":
      return { ...draft, prd: [artifact.prd] };
    case "system_design":
      return { ...draft, design_kind: artifact.design_kind };
    case "dev_task":
      return { ...draft, assignee: artifact.assignee ?? undefined };
    case "test_case":
      return { ...draft, steps_md: artifact.steps_md, expected_md: artifact.expected_md };
  }
}

export function toRequest(project: string, kind: ArtifactKind, draft: Draft): ArtifactUpsert {
  const request: ArtifactUpsert = {
    project,
    title: draft.title.trim(),
    body_md: draft.body_md,
    status: draft.status ?? null,
    change_note: draft.change_note.trim() || null,
  };
  switch (kind) {
    case "raw_requirement":
      return { ...request, source: draft.source.trim() };
    case "prd_item":
      return { ...request, acceptance_md: draft.acceptance_md };
    case "ui_spec":
      return { ...request, prd: draft.prd[0] ?? null };
    case "system_design":
      return { ...request, design_kind: draft.design_kind };
    case "dev_task":
      // An empty name clears the assignee. Null would leave it unchanged.
      return { ...request, assignee: draft.assignee ?? "" };
    case "test_case":
      return { ...request, steps_md: draft.steps_md, expected_md: draft.expected_md };
  }
}
