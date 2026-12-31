import type { ThemeConfig } from "ant-design-vue/es/config-provider/context";

/**
 * The one definition of VC Link's design tokens. Ant Design Vue reads them through
 * `antdTheme`; our own components read them as CSS variables from `cssVariables`.
 */
const color = {
  primary: "#2563eb",
  primaryHover: "#1d4ed8",
  primarySoft: "#eff6ff",
  primaryBorder: "#bfdbfe",
  canvas: "#f7f8fa",
  surface: "#ffffff",
  surfaceMuted: "#f9fafb",
  border: "#e5e7eb",
  borderStrong: "#d1d5db",
  text: "#1f2328",
  textSecondary: "#656d76",
  textPlaceholder: "#6b7280",
  success: "#15803d",
  successSoft: "#f0fdf4",
  successBorder: "#bbf7d0",
  warning: "#b45309",
  warningSoft: "#fffbeb",
  warningBorder: "#fde68a",
  danger: "#dc2626",
  dangerText: "#b91c1c",
  dangerSoft: "#fef2f2",
  dangerBorder: "#fecaca",
  console: "#1f2328",
  consoleText: "#e6edf3",
} as const;

const font = {
  sans: 'system-ui, -apple-system, "Segoe UI", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Noto Sans SC", "WenQuanYi Micro Hei", sans-serif',
  mono: 'ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace',
} as const;

const size = {
  fontXs: 12,
  fontSm: 13,
  font: 14,
  fontLg: 16,
  fontXl: 20,
  radius: 6,
  space1: 4,
  space2: 8,
  space3: 12,
  space4: 16,
  space5: 20,
  space6: 24,
  space8: 32,
  navWidth: 208,
  topbarHeight: 52,
  drawerWidth: 560,
  drawerWideWidth: 680,
} as const;

export const antdTheme: ThemeConfig = {
  token: {
    colorPrimary: color.primary,
    colorInfo: color.primary,
    colorLink: color.primary,
    colorLinkHover: color.primaryHover,
    colorSuccess: color.success,
    colorWarning: color.warning,
    colorError: color.danger,
    colorBgLayout: color.canvas,
    colorBgContainer: color.surface,
    colorBorder: color.borderStrong,
    colorBorderSecondary: color.border,
    colorText: color.text,
    colorTextSecondary: color.textSecondary,
    colorTextDescription: color.textSecondary,
    colorTextPlaceholder: color.textPlaceholder,
    fontFamily: font.sans,
    fontSize: size.font,
    borderRadius: size.radius,
    controlHeight: 32,
    wireframe: false,
  },
};

const kebab = (name: string): string =>
  name.replace(/([a-z])([A-Z0-9])/g, "$1-$2").toLowerCase();

export function cssVariables(): Record<string, string> {
  const variables: Record<string, string> = {};
  for (const [name, value] of Object.entries(color)) variables[`--color-${kebab(name)}`] = value;
  for (const [name, value] of Object.entries(font)) variables[`--font-${kebab(name)}`] = value;
  for (const [name, value] of Object.entries(size)) variables[`--${kebab(name)}`] = `${value}px`;
  return variables;
}

export function applyCssVariables(root: HTMLElement = document.documentElement): void {
  for (const [name, value] of Object.entries(cssVariables())) root.style.setProperty(name, value);
}
