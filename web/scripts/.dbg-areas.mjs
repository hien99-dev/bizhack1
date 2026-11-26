import { chromium } from "playwright-core"
import { homedir } from "node:os"
const exe = `${homedir()}/.cache/ms-playwright/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell`
const browser = await chromium.launch({ executablePath: exe, headless: true })
const page = await (await browser.newContext({ viewport: { width: 1440, height: 900 } })).newPage()
try {
  await page.goto("http://127.0.0.1:3111/campaigns/new?step=country", { waitUntil: "networkidle" })
  await page.evaluate(() => localStorage.clear())
  await page.goto("http://127.0.0.1:3111/campaigns/new?step=country", { waitUntil: "networkidle" })
  await page.getByRole("radio", { name: /Serbia/ }).first().click()
  await page.getByRole("button", { name: /^Next:/ }).click()
  await page.getByRole("checkbox", { name: /Play centres/ }).click()
  await page.getByRole("checkbox", { name: /Hotels/ }).click()
  await page.getByRole("button", { name: /Pick cities|Add city/ }).click()
  const opts = await page.getByRole("option").evaluateAll((els) => els.map((e) => e.textContent))
  console.log("options:", opts.slice(0, 12))
  await page.getByRole("option", { name: /Novi Sad/ }).click()
  await page.waitForTimeout(500)
  const opts2 = await page.getByRole("option").evaluateAll((els) => els.map((e) => e.textContent))
  console.log("after:", opts2.slice(0, 5), "count", opts2.length)
  await page.screenshot({ path: ".screenshots/dbg-areas.png" })
} catch (e) { console.log(String(e).slice(0, 400)) } finally { await browser.close() }
