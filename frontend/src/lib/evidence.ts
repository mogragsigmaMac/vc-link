import type { Evidence } from "../api/types";

const TEXT_SUFFIX = /\.(log|txt|json|csv|md|xml|ya?ml|html?|out|err)$/i;
/** Larger logs are offered as a download instead of being pulled into the page. */
const MAX_INLINE_BYTES = 1024 * 1024;

export type Preview = "image" | "video" | "text" | "none";

export function previewOf(evidence: Pick<Evidence, "kind" | "filename" | "size">): Preview {
  if (evidence.kind === "screenshot") return "image";
  if (evidence.kind === "recording") return "video";
  return TEXT_SUFFIX.test(evidence.filename) && evidence.size <= MAX_INLINE_BYTES ? "text" : "none";
}
