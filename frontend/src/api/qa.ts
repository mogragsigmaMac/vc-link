import { http, multipart, unwrap } from "./client";
import type {
  Evidence,
  Feedback,
  FeedbackSubmit,
  FeedbackSummary,
  ImpactFlag,
  RoutedCategory,
  TestRun,
  TestRunSubmit,
  TestRunSummary,
  VerifyResult,
} from "./types";

export const uploadEvidence = (project: string, file: File): Promise<Evidence> =>
  unwrap(
    http.POST("/api/v1/evidence", {
      body: { project, file: file.name },
      bodySerializer: multipart({ project }, file),
    }),
  );

export const getEvidence = (project: string, ref: string): Promise<Evidence> =>
  unwrap(http.GET("/api/v1/evidence", { params: { query: { project, ref } } }));

export const listUnattachedEvidence = async (project: string): Promise<Evidence[]> =>
  (await unwrap(http.GET("/api/v1/evidence/unattached", { params: { query: { project } } })))
    .evidence;

export const readEvidenceText = (project: string, ref: string): Promise<string> =>
  unwrap(
    http.GET("/api/v1/evidence/content", {
      params: { query: { project, ref } },
      parseAs: "text",
    }),
  );

export const listTestRuns = async (project: string): Promise<TestRunSummary[]> =>
  (await unwrap(http.GET("/api/v1/test-runs", { params: { query: { project } } }))).test_runs;

export const getTestRun = (project: string, ref: string): Promise<TestRun> =>
  unwrap(http.GET("/api/v1/test-runs/detail", { params: { query: { project, ref } } }));

export const submitTestRun = (body: TestRunSubmit): Promise<TestRun> =>
  unwrap(http.POST("/api/v1/test-runs", { body }));

export const listFeedback = async (project: string): Promise<FeedbackSummary[]> =>
  (await unwrap(http.GET("/api/v1/feedback", { params: { query: { project } } }))).feedback;

export const getFeedback = (project: string, ref: string): Promise<Feedback> =>
  unwrap(http.GET("/api/v1/feedback/detail", { params: { query: { project, ref } } }));

export const submitFeedback = (body: FeedbackSubmit): Promise<Feedback> =>
  unwrap(http.POST("/api/v1/feedback", { body }));

export const routeFeedback = (
  project: string,
  ref: string,
  category: RoutedCategory,
  targets: string[],
): Promise<Feedback> =>
  unwrap(http.POST("/api/v1/feedback/route", { body: { project, ref, category, targets } }));

export type TriageDecision =
  | { duplicate_of: string }
  | { reason: string }
  | { category: RoutedCategory; targets: string[] };

export const triageFeedback = (
  project: string,
  ref: string,
  decision: TriageDecision,
): Promise<Feedback> =>
  unwrap(http.POST("/api/v1/feedback/triage", { body: { project, ref, ...decision } }));

export const resolveFeedback = (project: string, ref: string): Promise<Feedback> =>
  unwrap(http.POST("/api/v1/feedback/resolve", { body: { project, ref } }));

export const verifyFeedback = (
  project: string,
  ref: string,
  verification: { result: VerifyResult; build_ref: string; evidence_ids: string[] },
): Promise<Feedback> =>
  unwrap(http.POST("/api/v1/feedback/verify", { body: { project, ref, ...verification } }));

export const listImpactFlags = async (
  project: string,
  includeAcknowledged: boolean,
): Promise<ImpactFlag[]> =>
  (
    await unwrap(
      http.GET("/api/v1/impact-flags", {
        params: { query: { project, include_acknowledged: includeAcknowledged } },
      }),
    )
  ).impact_flags;

export type Acknowledgement =
  | { resolution: "no_code_change"; reason: string }
  | { resolution: "linked_tasks"; task_refs: string[]; reason: string | null };

export const acknowledgeImpact = (project: string, ref: string, ack: Acknowledgement) =>
  unwrap(http.POST("/api/v1/impact-flags/ack", { body: { project, ref, ...ack } }));
