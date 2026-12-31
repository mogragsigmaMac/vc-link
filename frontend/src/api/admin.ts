import { http, unwrap } from "./client";
import type { AdminUser, ApiKey, IssuedKey, Project, Role } from "./types";

export const listProjects = async (): Promise<Project[]> =>
  (await unwrap(http.GET("/api/v1/projects"))).projects;

export const createProject = (key: string, name: string): Promise<Project> =>
  unwrap(http.POST("/api/v1/admin/projects", { body: { key, name } }));

export const archiveProject = (key: string) =>
  unwrap(http.POST("/api/v1/admin/projects/archive", { body: { key, dry_run: false } }));

export const listUsers = async (): Promise<AdminUser[]> =>
  (await unwrap(http.GET("/api/v1/admin/users"))).users;

export const addMember = (project: string, user: string, role: Role) =>
  unwrap(http.POST("/api/v1/admin/members", { body: { project, user, role } }));

export const removeMember = (project: string, user: string) =>
  unwrap(http.POST("/api/v1/admin/members/remove", { body: { project, user } }));

export const setUserRole = (user: string, role: Role) =>
  unwrap(http.POST("/api/v1/admin/users/role", { body: { user, role } }));

export const disableUser = (user: string) =>
  unwrap(http.POST("/api/v1/admin/users/disable", { body: { user } }));

export const listKeys = async (): Promise<ApiKey[]> =>
  (await unwrap(http.GET("/api/v1/admin/keys"))).keys;

export const issueKey = (
  user: string,
  label: string | null,
  expiresDays: number | null,
): Promise<IssuedKey> =>
  unwrap(http.POST("/api/v1/admin/keys", { body: { user, label, expires_days: expiresDays } }));

export const revokeKey = (prefix: string) =>
  unwrap(http.POST("/api/v1/admin/keys/revoke", { body: { prefix, dry_run: false } }));
