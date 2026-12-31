import type { Directive } from "vue";

const apply = (el: HTMLElement, label: string | undefined): void => {
  if (label !== undefined) el.querySelector("input")?.setAttribute("aria-label", label);
};

/** Names a Select that has no visible label. Ant Design Vue puts `aria-label` on its outer div. */
export const vLabel: Directive<HTMLElement, string | undefined> = {
  mounted: (el, { value }) => apply(el, value),
  updated: (el, { value }) => apply(el, value),
};
