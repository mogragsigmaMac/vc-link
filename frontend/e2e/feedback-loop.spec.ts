import {
  choose,
  createItem,
  drawer,
  expect,
  linkTo,
  logFile,
  openModule,
  screenshotFile,
  section,
  setStatus,
  test,
  upload,
} from "./fixtures";

test("a design defect goes from a real run to a verified fix", async ({ openAs, team }) => {
  const pm = await openAs(team.people.pm.key);
  const dev = await openAs(team.people.dev.key);
  const qa = await openAs(team.people.qa.key);

  const prd = await createItem(pm, "PRD", "新建 PRD", async (form) => {
    await form.getByLabel("标题").fill("Key 吊销后的页面行为");
    await form.getByLabel("背景与说明").fill("吊销后，下一次操作会失败。");
  });
  const task = await createItem(dev, "开发任务", "新建任务", async (form) => {
    await form.getByLabel("标题").fill("实现 Key 吊销会话失效");
    await choose(form, "负责人", team.people.dev.name);
  });
  await linkTo(dev, prd);
  await openModule(dev, "Build 基线");
  for (const [build, baseline] of [["release:v0.3.0", true], ["git:3f9a1c2", false]] as const) {
    await dev.getByRole("button", { name: "登记构建" }).first().click();
    await drawer(dev).getByLabel("构建标识").fill(build);
    if (baseline) await drawer(dev).getByLabel("设为基线").check();
    await drawer(dev).getByRole("button", { name: "登记", exact: true }).click();
    await expect(drawer(dev).getByRole("heading", { name: build })).toBeVisible();
  }
  const testCase = await createItem(qa, "测试用例", "新建用例", async (form) => {
    await form.getByLabel("标题").fill("吊销后保存被拒绝");
    await form.getByLabel("步骤").fill("1. 登录\n2. 吊销 Key\n3. 点击保存");
    await form.getByLabel("预期结果").fill("保存被拒绝，并跳转到登录页");
  });

  // The run is refused until its failed case has evidence of its own.
  await openModule(qa, "测试运行");
  await qa.getByRole("button", { name: "提交测试运行" }).first().click();
  await expect(drawer(qa).getByText("git:3f9a1c2")).toBeVisible();
  await expect(drawer(qa).getByText("release:v0.3.0（基线）")).toBeVisible();
  await drawer(qa).getByLabel("运行摘要").fill("在 **git:3f9a1c2** 上完整走了一遍吊销流程。");
  await upload(drawer(qa), "上传整体证据", logFile("run.log", "POST /api/v1/prd/PRD-001 200\n"));
  await expect(drawer(qa).getByText("EV-001")).toBeVisible();
  await choose(drawer(qa), "运行过的用例", testCase);
  const result = drawer(qa).getByRole("group", { name: testCase, exact: true });
  await result.getByText("失败").click();
  await drawer(qa).getByRole("button", { name: "提交", exact: true }).click();
  await expect(drawer(qa).getByRole("alert")).toContainText(`${testCase} 失败，请上传`);
  await upload(result, `上传 ${testCase} 证据`, await screenshotFile(qa, "saved.png"));
  await expect(result.getByText("EV-002")).toBeVisible();
  await drawer(qa).getByRole("button", { name: "提交", exact: true }).click();
  await expect(drawer(qa).getByRole("heading", { name: /RUN-001/ })).toBeVisible();

  // Every role reads the same report, evidence included.
  for (const page of [pm, dev, qa]) {
    await page.goto(`/p/${team.project}/test-runs?ref=RUN-001`);
    const results = section(page, "用例结果");
    await expect(results.getByText("失败")).toBeVisible();
    const shot = results.getByRole("img", { name: /saved\.png/ });
    await expect
      .poll(() => shot.evaluate((image: HTMLImageElement) => image.naturalWidth))
      .toBeGreaterThan(0);
    await expect(section(page, "运行证据").getByText("POST /api/v1/prd/PRD-001 200")).toBeVisible();
  }
  await expect(pm.getByRole("button", { name: "提交测试运行" })).toHaveCount(0);

  await section(qa, "用例结果").getByRole("button", { name: "提交反馈" }).click();
  await drawer(qa).getByRole("textbox", { name: "问题", exact: true }).fill("Key 吊销后仍能保存 PRD");
  await drawer(qa).getByText("高", { exact: true }).click();
  await drawer(qa).getByLabel("复现步骤").fill("用研发 Key 登录 Web\n超管吊销该 Key\n点击保存 PRD");
  await drawer(qa).getByRole("textbox", { name: "预期", exact: true }).fill("保存被拒绝并跳转登录页");
  await drawer(qa).getByRole("textbox", { name: "实际", exact: true }).fill("保存成功，页面无提示");
  await upload(drawer(qa), "上传证据", await screenshotFile(qa, "actual.png"));
  await expect(drawer(qa).getByText("EV-003")).toBeVisible();
  await drawer(qa).getByRole("button", { name: "提交", exact: true }).click();
  await expect(drawer(qa).getByRole("heading", { name: /FB-001/ })).toBeVisible();
  await expect(drawer(qa).getByRole("link", { name: "RUN-001" })).toBeVisible();

  await section(qa, "分流").getByRole("button", { name: /回流产品修订/ }).click();
  await choose(section(qa, "分流"), "需要修订的条目", prd);
  await section(qa, "分流").getByRole("button", { name: "确认分流" }).click();
  await expect(section(qa, "修复")).toContainText("等待产品修复并满足下游门槛");

  // The inbox takes the PM straight to the feedback, where the gate explains what is missing.
  await pm.goto("/inbox");
  await pm.getByRole("link", { name: "FB-001" }).click();
  await section(pm, "修复").getByRole("button", { name: "标记为已修复" }).click();
  const gate = section(pm, "修复").getByRole("alert");
  await expect(gate).toContainText("还有 3 项没有完成，不能标记为已修复");
  await expect(gate).toContainText(`${prd} 还没有修订`);
  await expect(gate).toContainText(`${prd} 还没有回到就绪`);
  await expect(gate).toContainText("IMP-001 还没有确认");

  await gate.getByRole("link", { name: `打开 ${prd}` }).first().click();
  await expect(drawer(pm).getByText("待修订")).toBeVisible();
  await drawer(pm).getByRole("button", { name: "编辑" }).click();
  await drawer(pm).getByLabel("背景与说明").fill("吊销后，下一次操作跳转登录页并说明原因。");
  await choose(drawer(pm), "状态", "就绪");
  await drawer(pm).getByLabel("修改说明").fill("补充吊销后的提示");
  await drawer(pm).getByRole("button", { name: "保存" }).click();
  await expect(drawer(pm).getByRole("button", { name: "版本差异" })).toBeVisible();

  // Both the feedback and the revision flagged the task. The developer confirms each one.
  await dev.goto("/inbox");
  for (const flag of ["IMP-001", "IMP-002"]) {
    await dev.goto(`/p/${team.project}/impact?ref=${flag}`);
    await drawer(dev).getByRole("button", { name: `确认 ${flag}` }).click();
    const dialog = dev.getByRole("dialog", { name: new RegExp(`确认影响 ${flag}`) });
    await dialog.getByRole("button", { name: "确认影响" }).click();
    await expect(dialog.getByRole("alert")).toHaveText("请至少选择一个任务。");
    await choose(dialog, "关联任务", task);
    await dialog.getByRole("button", { name: "确认影响" }).click();
    await expect(drawer(dev).getByText(`由 ${task} 完成改动`)).toBeVisible();
  }

  await pm.goto(`/p/${team.project}/feedback?ref=FB-001`);
  await section(pm, "修复").getByRole("button", { name: "标记为已修复" }).click();
  await expect(section(pm, "修复").getByRole("alert")).toContainText(`${task} 还没有完成`);

  await dev.goto(`/p/${team.project}/tasks?ref=${task}`);
  await setStatus(dev, "已完成");

  await section(pm, "修复").getByRole("button", { name: "标记为已修复" }).click();
  await expect(drawer(pm).getByText("待复验")).toBeVisible();

  await openModule(dev, "Build 基线");
  await dev.getByRole("button", { name: "登记构建" }).first().click();
  await drawer(dev).getByLabel("构建标识").fill("git:7b2d9e1");
  await drawer(dev).getByRole("button", { name: "登记", exact: true }).click();
  await expect(drawer(dev).getByRole("heading", { name: "git:7b2d9e1" })).toBeVisible();

  await qa.goto("/inbox");
  await qa.getByRole("link", { name: "FB-001" }).click();
  const verification = section(qa, "复验");
  await expect(verification.getByText("git:7b2d9e1")).toBeVisible();
  await verification.getByRole("button", { name: "提交复验" }).click();
  await expect(verification.getByRole("alert")).toHaveText("请上传复验时的截图或日志。");
  await upload(verification, "上传复验证据", logFile("verify.log", "401 KEY_REVOKED\n"));
  await expect(verification.getByText("EV-004")).toBeVisible();
  await verification.getByRole("button", { name: "提交复验" }).click();
  await expect(drawer(qa).locator("header").getByText("已验证")).toBeVisible();
  await qa.goto("/inbox");
  await expect(qa.getByText("没有待办")).toBeVisible();
});
