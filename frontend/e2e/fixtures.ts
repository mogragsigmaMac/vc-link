import {
  expect,
  request,
  test as base,
  type APIRequestContext,
  type BrowserContext,
  type Locator,
  type Page,
} from "@playwright/test";
import type { paths } from "../src/api/schema";

type Role = "pm" | "dev" | "qa";
type IssuedKey =
  paths["/api/v1/admin/keys"]["post"]["responses"][200]["content"]["application/json"];

function required(name: string): string {
  const value = process.env[name];
  if (value === undefined || value === "") throw new Error(`${name} is not set. Use: make e2e`);
  return value;
}

export const ADMIN_KEY = required("VCL_E2E_ADMIN_KEY");

/** Statuses a test provokes on purpose. Chromium logs each one as a console error. */
const EXPECTED_STATUS = /Failed to load resource: .*\b(401|404|409|422)\b/;

export interface Team {
  project: string;
  name: string;
  people: Record<Role, { name: string; key: string }>;
}

interface Fixtures {
  /** A new project with one PM, one dev, and one QA, set up through the admin API. */
  team: Team;
  /** A signed-in page in its own browser context, so several people can work at once. */
  openAs: (apiKey: string) => Promise<Page>;
  /** Every page in the test, watched for errors nobody provoked. */
  newPage: () => Promise<Page>;
}

let teams = 0;

async function post<T>(api: APIRequestContext, path: string, data: object): Promise<T> {
  const response = await api.post(path, { data });
  expect(response.ok(), `${path}: ${await response.text()}`).toBe(true);
  return (await response.json()) as T;
}

export const test = base.extend<Fixtures>({
  newPage: async ({ browser, contextOptions, baseURL }, use) => {
    const problems: string[] = [];
    const contexts: BrowserContext[] = [];
    await use(async () => {
      const context = await browser.newContext({
        ...contextOptions,
        baseURL,
        viewport: { width: 1440, height: 900 },
        locale: "zh-CN",
      });
      contexts.push(context);
      const page = await context.newPage();
      page.on("pageerror", (error) => problems.push(`page error: ${error.message}`));
      page.on("console", (message) => {
        const text = message.text();
        if (["error", "warning"].includes(message.type()) && !EXPECTED_STATUS.test(text)) {
          problems.push(`console ${message.type()}: ${text}`);
        }
      });
      page.on("response", (response) => {
        if (response.status() >= 500) problems.push(`${response.status()} ${response.url()}`);
      });
      return page;
    });
    for (const context of contexts) await context.close();
    expect(problems).toEqual([]);
  },

  openAs: async ({ newPage }, use) => {
    await use(async (apiKey) => {
      const page = await newPage();
      await page.goto("/login");
      await signIn(page, apiKey);
      await expect(page).toHaveURL(/\/inbox$/);
      return page;
    });
  },

  team: async ({ baseURL }, use) => {
    const api = await request.newContext({
      baseURL,
      extraHTTPHeaders: { Authorization: `Bearer ${ADMIN_KEY}` },
    });
    const suffix = `${Date.now().toString(36)}${++teams}`.toUpperCase();
    const project = `E2E${suffix}`;
    const name = `示例项目 ${suffix}`;
    await post(api, "/api/v1/admin/projects", { key: project, name });
    const join = async (role: Role, person: string) => {
      const user = `${person}${suffix}`;
      await post(api, "/api/v1/admin/members", { project, user, role });
      const issued = await post<IssuedKey>(api, "/api/v1/admin/keys", { user, label: "e2e" });
      return { name: user, key: issued.api_key };
    };
    const people = {
      pm: await join("pm", "李娜"),
      dev: await join("dev", "王强"),
      qa: await join("qa", "赵敏"),
    };
    await api.dispose();
    await use({ project, name, people });
  },
});

export { expect };

export async function signIn(page: Page, apiKey: string): Promise<void> {
  await page.getByLabel("API Key").fill(apiKey);
  await page.getByRole("button", { name: "登录" }).click();
}

export const openModule = (page: Page, name: string): Promise<void> =>
  page.getByRole("navigation", { name: "主导航" }).getByRole("link", { name, exact: true }).click();

export const drawer = (page: Page): Locator => page.getByRole("complementary");

/** The section of the open drawer under this heading. */
export const section = (page: Page, title: string): Locator =>
  drawer(page).getByRole("region", { name: title, exact: true });

/** Pick from an Ant Design select, whose options render outside the form. */
export async function choose(scope: Page | Locator, label: string, option: string): Promise<void> {
  const page = "context" in scope ? scope : scope.page();
  const box = page.getByRole("combobox", { name: label, exact: true });
  // The chosen value lies over the input, so click the control around both.
  const control = scope.locator(".ant-select").filter({ has: box });
  await control.click();
  const list = page.locator(".ant-select-dropdown:visible");
  await list.locator(".ant-select-item-option").filter({ hasText: option }).first().click();
  // A multiple select stays open and would cover the fields below it.
  if ((await control.getAttribute("class"))?.includes("ant-select-multiple")) {
    await page.keyboard.press("Tab");
  }
  await expect(list).toHaveCount(0);
}

/** Pick files the way a person does: through the button that opens the file dialog. */
export async function upload(
  scope: Page | Locator,
  button: string,
  ...files: { name: string; mimeType: string; buffer: Buffer }[]
): Promise<void> {
  const page = "context" in scope ? scope : scope.page();
  const opened = page.waitForEvent("filechooser");
  await scope.getByRole("button", { name: button }).click();
  await (await opened).setFiles(files);
}

export const logFile = (name: string, text: string) => ({
  name,
  mimeType: "text/plain",
  buffer: Buffer.from(text),
});

/** A real picture of the current page, so previews show something recognizable. */
export const screenshotFile = async (page: Page, name: string) => ({
  name,
  mimeType: "image/png",
  buffer: await page.screenshot(),
});

/** Create an item from its module page and return the code the server gave it. */
export async function createItem(
  page: Page,
  module: string,
  button: string,
  fill: (form: Locator) => Promise<void>,
): Promise<string> {
  await openModule(page, module);
  await page.getByRole("button", { name: button }).first().click();
  await fill(drawer(page));
  await drawer(page).getByRole("button", { name: "创建" }).click();
  await expect(page).toHaveURL(/[?&]ref=/);
  await expect(drawer(page).getByRole("button", { name: "版本差异" })).toBeVisible();
  const code = new URL(page.url()).searchParams.get("ref");
  if (code === null) throw new Error("the new item did not open");
  return code;
}

export async function setStatus(page: Page, status: string): Promise<void> {
  await drawer(page).getByRole("button", { name: "更改状态" }).click();
  await page.getByRole("menuitem", { name: status, exact: true }).click();
  await expect(drawer(page).locator("header").getByText(status, { exact: true })).toBeVisible();
}

export async function linkTo(page: Page, code: string): Promise<void> {
  const chain = section(page, "溯源链");
  await chain.getByRole("button", { name: "添加关系" }).click();
  await choose(chain, "要关联的条目", code);
  await chain.getByRole("button", { name: "关联", exact: true }).click();
  await expect(chain.getByRole("list", { name: "直接关系" }).getByRole("link", { name: code }))
    .toBeVisible();
}
