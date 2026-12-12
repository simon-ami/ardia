import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const React = require("react");
const { renderToStaticMarkup } = require("react-dom/server");
const { useBrowser } = await import("../../state/browser/store.ts");
const { Offstage, useTooltip } = await import("../ui/useHover.ts");
const { TabPressArea } = await import("./TabPressArea.tsx");

const read = (path) => readFileSync(new URL(path, import.meta.url), "utf8");

test("SidebarPage marks non-current pages offstage and disables plainTooltip on them", () => {
  const page = read("./SidebarPage.tsx");
  assert.match(page, /<Offstage\.Provider value=\{!current\}>/);
  assert.match(page, /current \? rowLook : \{ \.\.\.rowLook, plainTooltip: false \}/);
  assert.match(page, /<SidebarRowLookContext\.Provider value=\{pageRowLook\}>/);
});

test("TabPressArea suppresses native tooltips while offstage", () => {
  const previous = useBrowser.getState().settings.showTabHoverMenu;
  useBrowser.getState().updateSettings({ showTabHoverMenu: false });
  try {
    const tab = {
      id: "tab-offstage-tooltip",
      url: "https://example.com/page",
      title: "Example Page",
      profileId: "p1",
    };
    const tooltipOf = (offstage, tooltip) => {
      let seen;
      function Probe() {
        const tree = TabPressArea({ windowId: "w1", tab, tooltip, children: null });
        seen = tree.props.children.props.tooltip;
        return null;
      }
      renderToStaticMarkup(
        React.createElement(Offstage.Provider, { value: offstage }, React.createElement(Probe)),
      );
      return seen;
    };

    assert.equal(tooltipOf(false), "Example Page\nexample.com");
    assert.equal(tooltipOf(true), undefined);
    assert.equal(tooltipOf(false, "Custom Tip"), "Custom Tip");
    assert.equal(tooltipOf(true, "Custom Tip"), undefined);
  } finally {
    useBrowser.getState().updateSettings({ showTabHoverMenu: previous });
  }
});

test("useTooltip hides text when offstage and passes it through when onstage", () => {
  function Probe({ text }) {
    return React.createElement("span", { "data-tip": useTooltip(text) ?? "" });
  }
  const render = (offstage) =>
    renderToStaticMarkup(
      React.createElement(Offstage.Provider, { value: offstage }, React.createElement(Probe, { text: "Tip" })),
    );
  assert.match(render(false), /data-tip="Tip"/);
  assert.match(render(true), /data-tip=""/);
});
