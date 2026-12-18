import { expect, test } from "@playwright/test";
import sample from "../src/sample.json" with { type: "json" };

const job = {
  repository: "owner/project", sha: "abc123".repeat(6) + "aaaa",
  expires: Date.now() / 1000 + 86400,
};

test("mobile sample, keyboard navigation and filters work without a scan", async ({ page }) => {
  await page.setViewportSize({width: 360, height: 780});
  const requests: string[] = [];
  page.on("request", r => { if (r.url().includes("/api/")) requests.push(r.url()); });
  await page.goto("/");
  await page.getByRole("button", {name:"How it works"}).click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toBeHidden();
  await page.getByRole("link", {name: "View sample report"}).click();
  await expect(page.locator("details")).toHaveCount(3);
  await page.getByRole("button", { name:"Privacy (1)" }).press("Enter");
  await expect(page.getByText("service.py:6")).toBeVisible();
  await expect(page.getByText("service.py:4")).toBeVisible();
  await expect(page.locator("details")).toHaveCount(1);
  await page.getByRole("button", { name:"License (1)" }).click();
  await expect(page.getByText("node_modules/network-helper")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(360);
  await page.reload();
  for (const [button, name] of [["report","RELEASE_GATE.md"], ["notices","NOTICES.txt"]]) {
    const downloading = page.waitForEvent("download");
    await page.getByRole("button", {name: "Download " + button}).click();
    expect((await downloading).suggestedFilename()).toBe(name);
  }
  expect(requests).toEqual([]);
});

test("slash focuses the repository field and still works inside URLs", async ({page}) => {
  await page.goto("/");
  const field = page.getByLabel("GitHub repository URL");
  await expect(field).toBeVisible();
  await page.keyboard.press("/");
  await expect(field).toBeFocused();
  await expect(field).toHaveValue("");
  await page.keyboard.type("https://github.com/owner/repo");
  await expect(field).toHaveValue("https://github.com/owner/repo");
});

test("correct an invalid link, submit once, refresh and download", async ({page}) => {
  const bodies: unknown[] = [];
  let complete = false;
  let checks = 0;
  await page.route("**/api/health", route => ++checks === 1
    ? route.fulfill({contentType: "text/html", body: "<p>Starting up</p>"})
    : route.fulfill({json: {status: "ok"}}));
  await page.route("**/api/scans", async route => {
    bodies.push(route.request().postDataJSON());
    await route.fulfill({status: 202, json: {id: "once"}});
  });
  await page.route("**/api/scans/once", route => route.fulfill({
    json: {...job, stage: complete ? "complete" : "scanning"},
  }));
  await page.route("**/api/scans/once/report", route => route.fulfill({json: sample}));
  await page.route("**/api/scans/once/artifacts/*", route => route.fulfill({body: "test download"}));
  await page.goto("/");
  const field = page.getByLabel("GitHub repository URL");
  for (const [input, message] of [
    ["", "Paste a public"], ["https://example.org/owner/project", "github.com"],
    ["https://github.com/owner/project/tree/main", "repository root"],
  ]) {
    await field.fill(input);
    await field.press("Enter");
    await expect(page.getByRole("alert")).toContainText(message);
    await expect(field).toHaveValue(input);
  }
  await field.fill("https://github.com/owner/project.git/");
  await field.press("Enter");
  await expect(page.getByRole("status")).toContainText("about a minute");
  await expect(page.getByRole("button", {name: "Submitting"})).toBeDisabled();
  expect(bodies).toEqual([]);
  await expect(page.locator('[aria-current="step"]')).toContainText("Checking code", {timeout: 10000});
  expect(checks).toBe(2);
  complete = true;
  await page.reload();
  await expect(page.getByRole("link", {name: "maps.ts:2"})).toHaveAttribute("href",
    `https://github.com/owner/project/blob/${job.sha}/maps.ts#L2`);
  expect(bodies).toEqual([{repositoryUrl: "https://github.com/owner/project"}]);
  for (const [button, name] of [["report","RELEASE_GATE.md"], ["notices","NOTICES.txt"]]) {
    const downloading = page.waitForEvent("download");
    await page.getByRole("button", {name: "Download " + button}).click();
    expect((await downloading).suggestedFilename()).toBe(name);
  }
});

test("retry a dropped connection and preserve partial findings and warnings", async ({page}) => {
  let reads = 0;
  await page.setViewportSize({width: 360, height: 780});
  await page.route("**/api/scans/recover", route => ++reads === 1 ? route.abort()
    : route.fulfill({json: {...job, stage:"complete"}}));
  const finding = { ...sample.findings[0], path: "long".repeat(40) + " file #1.ts" };
  await page.route("**/api/scans/recover/report", route => route.fulfill({json: {
    ...sample, status:"INCOMPLETE", warnings:["Missing license"], errors:["Some files unavailable"],
    findings:[finding],
  }}));
  await page.goto("/scans/recover");
  await expect(page.getByText("Connection lost.", { exact: false })).toBeVisible();
  await expect(page.getByText("Some files unavailable")).toBeVisible();
  await expect(page.getByText("Missing license")).toBeVisible();
  await expect(page.locator(".file-line a")).toHaveAttribute("href", /%20file%20%231.ts#L2$/);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(360);
  expect(reads).toBe(2);
});

test("busy service, failed job and expired session have distinct recovery messages", async ({page}) => {
  await page.route("**/api/health", route => route.fulfill({json: {status: "ok"}}));
  await page.route("**/api/scans", route => route.fulfill({status:429, json:{detail:"Queue is busy."}}));
  await page.goto("/");
  const field = page.getByLabel("GitHub repository URL");
  await field.fill("https://github.com/owner/project");
  await page.getByRole("button", { name:"Scan repository" }).click();
  await expect(page.getByRole("alert")).toContainText("Queue is busy");
  await expect(field).toHaveValue("https://github.com/owner/project");
  await page.route("**/api/scans/fail", route => route.fulfill({
    json: {...job, stage:"failed", message:"Repository exceeds the scan limits."},
  }));
  await page.goto("/scans/fail");
  await expect(page.getByRole("alert")).toContainText("exceeds the scan limits");
  await page.route("**/api/scans/expired", route => route.fulfill({
    status:404, json:{detail:"Scan has expired."},
  }));
  await page.goto("/scans/expired");
  await expect(page.getByRole("alert")).toContainText("expired");
  await expect(page.getByText("PASS")).toHaveCount(0);
});
