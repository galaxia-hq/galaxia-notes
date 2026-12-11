import { expect, test } from "./galaxia/test";
import { GATHERER } from "./galaxia/home";
import { binPage, showNotes } from "./notes-home";

test("Notes shares pages, edits, and the last page across gatherers", async ({ page, context }) => {
  async function open(alone = false) {
    const response = await page.request.post("/api/apps/open", {
      data: { app: "notes", gatherer: GATHERER, folder: null, alone },
    });
    expect(response.ok()).toBe(true);
    return (await response.json()) as { id: string; gatherer: string };
  }
  const first = await open();
  const second = await open(true);
  expect(first.gatherer).not.toBe(second.gatherer);
  const other = await context.newPage();
  await page.goto("/");
  await other.goto("/");
  const mainPanel = await showNotes(page, first.id);
  const otherPanel = await showNotes(other, second.id);
  await mainPanel.locator("#new-page").click();
  await page.keyboard.type("Shared notebook test");
  await page.keyboard.press("Enter");
  await expect(mainPanel.locator("#saved")).toHaveText("Saved");
  await expect(otherPanel.locator(".pg-row", { hasText: "Shared notebook test" })).toBeVisible();

  await other.close();
  const closed = await page.request.post("/api/apps/close", {
    data: { gatherer: second.gatherer, instance: second.id },
  });
  expect(closed.ok()).toBe(true);
  const reopened = await open(true);
  expect(reopened.id).not.toBe(second.id);
  const newView = await context.newPage();
  await newView.goto("/");
  const newPanel = await showNotes(newView, reopened.id);
  await expect(newPanel.locator("#title")).toHaveText("Shared notebook test");
  await binPage(newPanel, "Shared notebook test");
  await newView.close();
});
