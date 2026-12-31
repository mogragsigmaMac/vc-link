import { mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";
import App from "../src/App.vue";

vi.stubGlobal(
  "fetch",
  vi.fn(async () => ({
    ok: true,
    json: async () => ({ status: "ok", app: "ok", database: "ok" }),
  })),
);

describe("App shell", () => {
  it("renders the Phase 0 workbench skeleton", async () => {
    const wrapper = mount(App, {
      global: {
        stubs: {
          "a-menu": { template: "<nav><slot /></nav>" },
          "a-menu-item": { template: "<div><slot /></div>" },
          "a-card": { template: "<section><slot /></section>" },
          "a-alert": { props: ["message"], template: "<div>{{ message }}</div>" },
          "a-skeleton": { template: "<div>loading</div>" },
        },
      },
    });
    expect(wrapper.text()).toContain("VC Link");
    expect(wrapper.text()).toContain("Phase 0 骨架");
  });
});
