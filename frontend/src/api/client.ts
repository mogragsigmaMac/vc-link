import type { paths } from "./schema";

export type HealthResponse = paths["/health"]["get"]["responses"][200]["content"]["application/json"];
export type PrincipalResponse =
  paths["/api/v1/auth/whoami"]["get"]["responses"][200]["content"]["application/json"];

export async function fetchHealth(): Promise<HealthResponse> {
  const response = await fetch("/health");
  if (!response.ok) {
    throw new Error(`health check failed: HTTP ${response.status}`);
  }
  return (await response.json()) as HealthResponse;
}
