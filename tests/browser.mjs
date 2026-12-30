import { chromium } from "playwright";
import { spawn } from "node:child_process";
import { randomUUID } from "node:crypto";
import { existsSync } from "node:fs";
import assert from "node:assert/strict";
const port = String(20000 + Math.floor(Math.random() * 20000)),
  origin = "http://127.0.0.1:" + port;
const login = randomUUID(),
  pass = randomUUID();
const server = spawn(process.env.PYTHON || "python", ["-m", "tests.browser"], {
  env: {
    ...process.env,
    BROWSER_TEST_ID: login,
    BROWSER_TEST_SECRET: pass,
    BROWSER_TEST_PORT: port,
  },
  stdio: "inherit",
  windowsHide: true,
});
let browser;
try {
  for (let i = 0; i < 120; i++) {
    if (server.exitCode !== null) throw Error("Test server exited");
    if (
      await fetch(origin + "/health")
        .then((r) => r.ok)
        .catch(() => false)
    )
      break;
    await new Promise((r) => setTimeout(r, 1000));
  }
  const chrome = "C:/Program Files/Google/Chrome/Application/chrome.exe";
  browser = await chromium.launch({
    executablePath: existsSync(chrome) ? chrome : undefined,
    args: ["--enable-unsafe-swiftshader", "--disable-background-networking"],
  });
  const page = await browser.newPage({
    viewport: { width: 1440, height: 900 },
  });
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => {
    if (m.type() === "error") console.log(m.text().slice(0, 130));
  });
  await page.route("**/*", (r) =>
    r.request().url().startsWith(origin) ||
    r.request().url().startsWith("blob:")
      ? r.continue()
      : r.abort(),
  );
  await page.goto(origin);
  const snap = async (name) => {
    if (process.env.QA_PATH)
      await page.screenshot({
        path: process.env.QA_PATH + "/" + name + ".png",
      });
  };
  await page.waitForSelector(".entry");
  await snap("entry");
  await page.fill("[name=login]", login);
  await page.fill("[name=password]", pass);
  await page.click(".entry .primary");
  await page.waitForSelector(".record");
  await page
    .waitForSelector(".bubble", { timeout: 20000 })
    .catch(() => console.log("No map clusters"));
  await page.waitForTimeout(900);
  await snap("atlas");
  assert.match(await page.locator(".listhead h3").innerText(), /11,934/);
  await page.click(".totals .amber");
  await page.waitForFunction(() =>
    document.querySelector(".listhead h3")?.textContent.includes("457"),
  );
  const download = page.waitForEvent("download");
  await page.click(".export");
  const f = await download;
  const stream = await f.createReadStream();
  let text = "";
  for await (const buf of stream) text += buf.toString();
  assert.equal(text.trim().split("\n").length, 465);
  await page.locator(".record").first().click();
  await page.waitForSelector(".details");
  await snap("detail");
  assert.match(
    await page.locator(".details").innerText(),
    /Field verification required/,
  );
  await page.getByText("Actions", { exact: true }).click();
  await page.waitForSelector("input[name=cause]");
  await page.click(".file>button");
  await page.getByText("Clear all", { exact: true }).click();
  for (const q of ["401007EGA", "401SC065-F"]) {
    await page.fill(".search input", q);
    await page.locator(".record").filter({ hasText: q }).first().click();
    await page.waitForSelector(".details");
    assert.ok((await page.locator(".pin").innerText()).includes(q));
    await page.click(".file>button");
  }
  await page.setViewportSize({ width: 390, height: 844 });
  await page.reload();
  await page.waitForSelector(".record");
  await snap("mobile");
  assert.equal(await page.locator("input[type=file]").count(), 0);
  assert.equal(
    await page.evaluate(() => document.documentElement.scrollWidth),
    390,
  );
  assert.equal(await page.locator("nav .active").innerText(), "My sites");
  assert.ok(
    await page
      .locator(".totals button")
      .evaluateAll((items) =>
        items.every((x) => x.scrollWidth <= x.clientWidth + 1),
      ),
  );
  assert.deepEqual(errors, []);
  console.log(
    "PASS district sign-in, totals, candidates, export, actions form, alignment, school, mobile and gallery absence",
  );
} finally {
  await browser?.close();
  server.kill();
}
