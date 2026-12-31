import type { components } from "./schema";

type Schemas = components["schemas"];

export type ErrorBody = Schemas["ErrorBody"];
export type ErrorCode = Schemas["ErrorCode"];
export type UnmetCondition = Schemas["UnmetCondition"];

export type Principal = Schemas["PrincipalOut"];
export type Project = Schemas["ProjectOut"];
export type Role = Schemas["UserRole"];
export type Person = Schemas["PersonOut"];
export type AdminUser = Schemas["UserWithProjectsOut"];
export type ApiKey = Schemas["KeyOut"];
export type IssuedKey = Schemas["IssuedKeyOut"];
export type Channel = Schemas["KeyChannel"];

export type EntityKind = Schemas["EntityKind"];
export type RawRequirement = Schemas["RawRequirementOut"];
export type PrdItem = Schemas["PrdItemOut"];
export type UiSpec = Schemas["UiSpecOut"];
export type UiSpecDetail = Schemas["UiSpecDetailOut"];
export type UiSpecImage = Schemas["UiSpecImageOut"];
export type SystemDesign = Schemas["SystemDesignOut"];
export type DevTask = Schemas["DevTaskOut"];
export type TestCase = Schemas["TestCaseOut"];
export type Artifact = RawRequirement | PrdItem | UiSpec | SystemDesign | DevTask | TestCase;
export type ArtifactKind = Artifact["kind"];
export type ArtifactRow = Schemas["ArtifactRowOut"];
export type ArtifactUpsert = Schemas["ArtifactUpsertRequest"];
export type DesignKind = Schemas["SystemDesignKind"];
export type CaseResult = Schemas["TestCaseResult"];

export type RefItem = Schemas["RefItem"];
export type ChainNode = Schemas["ChainNodeOut"];
export type Lineage = Schemas["LineageOut"];
export type LineageLink = Schemas["LineageLinkOut"];
export type TraceRel = Schemas["TraceRel"];
export type Revision = Schemas["AuthoredRevisionOut"];
export type RevisionDiff = Schemas["RevisionDiffOut"];

export type Build = Schemas["BuildOut"];
export type Evidence = Schemas["EvidenceOut"];
export type EvidenceKind = Schemas["EvidenceKind"];
export type TestRunSummary = Schemas["TestRunSummaryOut"];
export type TestRun = Schemas["TestRunOut"];
export type TestRunSubmit = Schemas["TestRunSubmitRequest"];
export type RunResult = Schemas["RunResult"];
export type FeedbackSummary = Schemas["FeedbackSummaryOut"];
export type Feedback = Schemas["FeedbackOut"];
export type FeedbackSubmit = Schemas["FeedbackSubmitRequest"];
export type FeedbackStatus = Schemas["FeedbackStatus"];
export type FeedbackCategory = Schemas["FeedbackCategory"];
export type RoutedCategory = Exclude<FeedbackCategory, "unclassified">;
export type Severity = Schemas["Severity"];
export type Baseline = Schemas["FeedbackBaseline"];
export type VerifyResult = Schemas["VerifyResult"];
export type ImpactFlag = Schemas["ImpactFlagOut"];
export type ImpactResolution = Schemas["ImpactResolution"];
export type Inbox = Schemas["InboxOut"];
export type InboxProject = Schemas["InboxProjectOut"];

export type StatusValue =
  | Schemas["RawRequirementStatus"]
  | Schemas["PrdItemStatus"]
  | Schemas["UiSpecStatus"]
  | Schemas["SystemDesignStatus"]
  | Schemas["DevTaskStatus"]
  | Schemas["TestCaseStatus"]
  | Schemas["TestCaseResult"]
  | Schemas["FeedbackStatus"]
  | Schemas["ProjectStatus"]
  | Schemas["UserStatus"];
