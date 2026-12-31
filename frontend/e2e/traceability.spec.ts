import {
  choose,
  createItem,
  drawer,
  expect,
  linkTo,
  openModule,
  screenshotFile,
  section,
  setStatus,
  test,
  upload,
} from "./fixtures";

test("a requirement can be traced to a build, and a PRD edit shows its diff", async ({
  openAs,
  team,
}) => {
  const pm = await openAs(team.people.pm.key);
  const requirement = await createItem(pm, "原始需求", "新建需求", async (form) => {
    await form.getByLabel("标题").fill("吊销 Key 后要立刻失效");
    await form.getByLabel("来源").fill("客户访谈");
    await form.getByLabel("需求内容").fill("离职同事的 Key 吊销后，不能再改任何内容。");
  });
  const prd = await createItem(pm, "PRD", "新建 PRD", async (form) => {
    await form.getByLabel("标题").fill("Key 吊销后的页面行为");
    await form.getByLabel("背景与说明").fill("# 背景\n\n吊销后保留当前页面。\n\n提示用户重新登录。");
    await form.getByLabel("验收标准").fill("- 下一次操作返回 401\n- 跳转到登录页");
  });
  await linkTo(pm, requirement);

  // The spec is created from its PRD, so the parent is already filled in.
  await section(pm, "UI 规范").getByRole("button", { name: "新建 UI 规范" }).click();
  await drawer(pm).getByLabel("标题").fill("登录页提示规范");
  await drawer(pm).getByLabel("规范内容").fill("提示条使用琥珀色，放在标题下方。");
  await drawer(pm).getByRole("button", { name: "创建" }).click();
  await expect(drawer(pm).getByRole("heading", { name: /^UIS-001/ })).toBeVisible();
  await drawer(pm).getByLabel("图片说明").fill("提示条位置");
  await upload(section(pm, "示例图"), "上传示例图", await screenshotFile(pm, "mockup.png"));
  const picture = section(pm, "示例图").getByRole("img", { name: "提示条位置" });
  await expect(picture).toBeVisible();
  await expect
    .poll(() => picture.evaluate((image: HTMLImageElement) => image.naturalWidth))
    .toBeGreaterThan(0);
  await section(pm, "示例图").getByText("预览").click();
  await expect(pm.locator(".ant-image-preview-img")).toBeVisible();
  // The viewer listens for Escape once its opening animation has moved the focus into it.
  await expect(async () => {
    await pm.keyboard.press("Escape");
    await expect(pm.locator(".ant-image-preview-img")).toBeHidden({ timeout: 1_000 });
  }).toPass();

  const dev = await openAs(team.people.dev.key);
  const design = await createItem(dev, "系统设计", "新建设计", async (form) => {
    await form.getByLabel("标题").fill("提示条 Token 映射");
    await choose(form, "类型", "Design Token 映射");
    await form.getByLabel("设计内容").fill("琥珀色 → `colorWarning`");
  });
  await linkTo(dev, prd);
  const task = await createItem(dev, "开发任务", "新建任务", async (form) => {
    await form.getByLabel("标题").fill("实现 Key 吊销会话失效");
    await choose(form, "负责人", team.people.dev.name);
  });
  await linkTo(dev, design);
  const chain = section(dev, "溯源链");
  for (const code of [requirement, prd, design]) {
    await expect(chain.getByRole("link", { name: new RegExp(code) }).first()).toBeVisible();
  }

  // A wrong link can be taken back.
  await linkTo(dev, requirement);
  await chain.getByRole("button", { name: `解除与 ${requirement} 的关系` }).click();
  await dev.getByRole("button", { name: "解除", exact: true }).click();
  await expect(chain.getByRole("button", { name: `解除与 ${requirement} 的关系` })).toHaveCount(0);

  await openModule(dev, "Build 基线");
  await dev.getByRole("button", { name: "登记构建" }).first().click();
  await drawer(dev).getByLabel("构建标识").fill("git:3f9a1c2");
  await drawer(dev).getByLabel("测试环境地址").fill("https://staging.example.com");
  await drawer(dev).getByRole("button", { name: "登记", exact: true }).click();
  await drawer(dev).getByRole("button", { name: "设为基线" }).click();
  await expect(
    dev.getByRole("row", { name: /git:3f9a1c2/ }).getByText("当前基线"),
  ).toBeVisible();

  // The live search takes a code or part of a title.
  await pm.getByLabel("按编号或名称搜索").fill("页面行为");
  await pm.locator(".ant-select-item-option").filter({ hasText: prd }).click();
  await expect(drawer(pm).getByRole("heading", { name: /Key 吊销后的页面行为/ })).toBeVisible();

  // Someone else saves first, so this edit has to be reconciled.
  const colleague = await openAs(team.people.pm.key);
  await colleague.goto(pm.url());
  await drawer(pm).getByRole("button", { name: "编辑" }).click();
  await setStatus(colleague, "就绪");
  await drawer(pm)
    .getByLabel("背景与说明")
    .fill("# 背景\n\n吊销后保留当前页面。\n\n跳转到登录页，并说明 Key 已被吊销。");
  await drawer(pm).getByLabel("修改说明").fill("明确吊销后的去向");
  await drawer(pm).getByRole("button", { name: "保存" }).click();
  const conflict = drawer(pm).getByRole("alert");
  await expect(conflict).toContainText("内容已被他人更新到 v2，你正在编辑的是 v1。");
  await conflict.getByRole("button", { name: "用我的内容覆盖" }).click();
  await expect(drawer(pm).getByText("v3", { exact: true })).toBeVisible();

  await drawer(pm).getByRole("button", { name: "版本差异" }).click();
  const diff = pm.getByRole("dialog", { name: `${prd} 版本差异` });
  await expect(diff.getByText("明确吊销后的去向")).toBeVisible();
  await expect(diff.locator("tr.removed")).toContainText("提示用户重新登录。");
  await expect(diff.locator("tr.added")).toContainText("跳转到登录页，并说明 Key 已被吊销。");

  // The edit reaches the developer as an impact flag on the task's chain.
  await dev.goto("/inbox");
  await expect(dev.getByRole("row", { name: new RegExp(`${task}.*${prd}`) }).first()).toBeVisible();
});
