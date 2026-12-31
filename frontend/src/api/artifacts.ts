import { http, multipart, unwrap } from "./client";
import type {
  Artifact,
  ArtifactKind,
  ArtifactRow,
  ArtifactUpsert,
  Build,
  Lineage,
  RefItem,
  Revision,
  RevisionDiff,
  TraceRel,
  UiSpecDetail,
} from "./types";

export const listArtifacts = async (project: string, kind: ArtifactKind): Promise<ArtifactRow[]> =>
  (await unwrap(http.GET("/api/v1/artifacts/list", { params: { query: { project, kind } } })))
    .items;

export const getArtifact = (project: string, ref: string, kind: ArtifactKind): Promise<Artifact> =>
  unwrap(http.GET("/api/v1/artifacts", { params: { query: { project, ref, kind } } }));

export function saveArtifact(kind: ArtifactKind, body: ArtifactUpsert): Promise<Artifact> {
  switch (kind) {
    case "raw_requirement":
      return unwrap(http.POST("/api/v1/requirements", { body }));
    case "prd_item":
      return unwrap(http.POST("/api/v1/prd-items", { body }));
    case "ui_spec":
      return unwrap(http.POST("/api/v1/ui-specs", { body }));
    case "system_design":
      return unwrap(http.POST("/api/v1/system-designs", { body }));
    case "dev_task":
      return unwrap(http.POST("/api/v1/tasks", { body }));
    case "test_case":
      return unwrap(http.POST("/api/v1/test-cases", { body }));
  }
}

export const getUiSpec = (project: string, ref: string): Promise<UiSpecDetail> =>
  unwrap(http.GET("/api/v1/ui-specs", { params: { query: { project, ref } } }));

export function uploadUiSpecImage(project: string, ref: string, file: File, caption: string) {
  const fields = { project, ref, caption };
  return unwrap(
    http.POST("/api/v1/ui-specs/images", {
      body: { ...fields, file: file.name },
      bodySerializer: multipart(fields, file),
    }),
  );
}

export const uiSpecImageUrl = (project: string, imageId: string): string =>
  `/api/v1/ui-specs/images/content?${new URLSearchParams({ project, image_id: imageId })}`;

export const getLineage = (project: string, ref: string, kind: ArtifactKind): Promise<Lineage> =>
  unwrap(http.GET("/api/v1/trace/lineage", { params: { query: { project, ref, kind } } }));

const traceBody = (project: string, from: string, to: string, rel: TraceRel) => ({
  project,
  from,
  to,
  rel,
  dry_run: false,
});

export const linkTrace = (project: string, from: string, to: string, rel: TraceRel) =>
  unwrap(http.POST("/api/v1/trace/link", { body: traceBody(project, from, to, rel) }));

export const unlinkTrace = (project: string, from: string, to: string, rel: TraceRel) =>
  unwrap(http.POST("/api/v1/trace/unlink", { body: traceBody(project, from, to, rel) }));

export const listRevisions = async (
  project: string,
  ref: string,
  kind: ArtifactKind,
): Promise<Revision[]> =>
  (await unwrap(http.GET("/api/v1/revisions", { params: { query: { project, ref, kind } } })))
    .revisions;

export const getRevisionDiff = (
  project: string,
  ref: string,
  kind: ArtifactKind,
  fromVersion: number,
  toVersion: number,
): Promise<RevisionDiff> =>
  unwrap(
    http.GET("/api/v1/revisions/diff", {
      params: {
        query: { project, ref, kind, from_version: fromVersion, to_version: toVersion },
      },
    }),
  );

export const resolveRef = async (project: string, ref: string): Promise<RefItem> =>
  (await unwrap(http.POST("/api/v1/refs/resolve", { body: { project, ref, intent: "read" } })))
    .item;

export const searchItems = async (project: string, query: string): Promise<RefItem[]> =>
  (await unwrap(http.POST("/api/v1/search", { body: { project, query } }))).items;

/** Newest first. */
export const listBuilds = async (project: string): Promise<Build[]> =>
  (await unwrap(http.GET("/api/v1/builds", { params: { query: { project } } }))).builds.reverse();

export const registerBuild = (
  project: string,
  build: { build_ref: string; env_url: string | null; notes_md: string; baseline: boolean },
) => unwrap(http.POST("/api/v1/builds", { body: { project, ...build } }));
