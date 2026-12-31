import { http, unwrap } from "./client";
import type { Inbox, Person, Principal } from "./types";

export const login = (apiKey: string) =>
  unwrap(http.POST("/api/v1/auth/login", { body: { api_key: apiKey } }));

export const logout = () => unwrap(http.POST("/api/v1/auth/logout"));

export const whoami = (): Promise<Principal> => unwrap(http.GET("/api/v1/auth/whoami"));

export const fetchInbox = (): Promise<Inbox> => unwrap(http.GET("/api/v1/inbox"));

export const listPeople = async (project: string): Promise<Person[]> =>
  (await unwrap(http.GET("/api/v1/projects/people", { params: { query: { project } } }))).people;
