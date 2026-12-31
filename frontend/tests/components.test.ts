import { flushPromises, mount } from "@vue/test-utils";
import { Select } from "ant-design-vue";
import { describe, expect, it, vi } from "vitest";
import { createMemoryHistory, createRouter } from "vue-router";
import GateNotice from "../src/components/GateNotice.vue";
import RefSelect from "../src/components/RefSelect.vue";

const { TASK } = vi.hoisted(() => ({
  TASK: { id: "1", kind: "dev_task", code: "TASK-021", title: "实现会话失效", status: "todo" },
}));
vi.mock("../src/api/artifacts", () => ({ listArtifacts: async () => [TASK] }));

describe("RefSelect", () => {
  it("reports the row that was just picked, not the previous choice", async () => {
    const wrapper = mount(RefSelect, {
      props: { project: "VCL", kinds: ["dev_task"], label: "关联任务", modelValue: [] },
    });
    await flushPromises();
    wrapper.getComponent(Select).vm.$emit("change", "TASK-021");
    expect(wrapper.emitted("pick")).toEqual([[[TASK]]]);
    expect(wrapper.emitted("update:modelValue")).toEqual([[["TASK-021"]]]);
    expect(wrapper.get("input").attributes("aria-label")).toBe("关联任务");
  });
});

describe("GateNotice", () => {
  it("lists every unmet item with a link to it", () => {
    const page = { template: "<div />" };
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: "/", component: page },
        ...["prds", "impact"].map((name) => ({
          path: `/p/:project/${name}`,
          name,
          component: page,
        })),
      ],
    });
    const wrapper = mount(GateNotice, {
      props: {
        project: "VCL",
        unmet: [
          { condition: "target_revised", code: "PRD-007", reason: "" },
          { condition: "impact_acknowledged", code: "IMP-001", reason: "" },
        ],
      },
      global: { plugins: [router] },
    });
    expect(wrapper.get("[role=alert]").text()).toContain("还有 2 项没有完成");
    expect(wrapper.findAll("a").map((link) => link.attributes("href"))).toEqual([
      "/p/VCL/prds?ref=PRD-007",
      "/p/VCL/impact?ref=IMP-001",
    ]);
  });
});
