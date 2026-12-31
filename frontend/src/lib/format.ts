import dayjs from "dayjs";
import relativeTime from "dayjs/plugin/relativeTime";
import "dayjs/locale/zh-cn";

dayjs.extend(relativeTime);
dayjs.locale("zh-cn");

export const formatTime = (iso: string): string => dayjs(iso).format("YYYY-MM-DD HH:mm");

export const fromNow = (iso: string): string => dayjs(iso).fromNow();

export const isPast = (iso: string): boolean => dayjs(iso).isBefore(dayjs());

export function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

/** A key that makes a retried submission return the first result instead of a second record. */
export function submissionKey(): string {
  // crypto.randomUUID needs HTTPS, and internal servers may run on plain HTTP.
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return `web-${Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("")}`;
}
