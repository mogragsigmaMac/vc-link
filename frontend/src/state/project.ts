import { computed, ref } from "vue";
import type { Project } from "../api/types";
import { session } from "./session";

const STORAGE_KEY = "vcl.project";
const chosen = ref<string | null>(localStorage.getItem(STORAGE_KEY));

export const projects = computed<readonly Project[]>(() => session.principal?.projects ?? []);

/** The project in the switcher: the last one opened, else the first active one. */
export const currentProject = computed<Project | null>(
  () =>
    projects.value.find((project) => project.key === chosen.value) ??
    projects.value.find((project) => project.status === "active") ??
    projects.value[0] ??
    null,
);

export function chooseProject(key: string): void {
  chosen.value = key;
  localStorage.setItem(STORAGE_KEY, key);
}

/** Archived projects are read-only, so their pages offer no write actions. */
export const isActive = (key: string): boolean =>
  projects.value.some((project) => project.key === key && project.status === "active");
