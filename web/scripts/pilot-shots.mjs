#!/usr/bin/env node
/**
 * Read-only screenshots of a campaign (dashboard, organisations, leads, one lead sheet) at 1440px.
 *
 *   node scripts/pilot-shots.mjs <campaign-id> [prefix] [light|dark]
 *
 * Env: E2E_BASE_URL (http://127.0.0.1:3111), CHROMIUM_PATH.
 */

import { existsSync, mkdirSync } from "node:fs"
import { homedir } from "node:os"
import { dirname, join } from "node:path"
import { fileURLToPath } from "node:url"

import { chromium } from "playwright-core"

const WEB = join(dirname(fileURLToPath(import.meta.url)), "..")
const BASE = process.env.E2E_BASE_URL ?? "http://127.0.0.1:3111"
const SHOTS = join(WEB, ".screenshots")
const [id, prefix = "pilot", theme = "light"] = process.argv.slice(2)

function defaultChromium() {
  const root = join(homedir(), ".cache", "ms-playwright")
  for (const rel of ["chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell", "chromium-1243/chrome-linux64/chrome"]) {
    if (existsSync(join(root, rel))) return join(root, rel)
  }
  return undefined
}

async function settle(page) {
  await page.locator("main h1").first().waitFor({ timeout: 20_000 })
  await page.waitForFunction(() => !document.querySelector('main [data-slot="skeleton"]'), null, { timeout: 20_000 }).catch(() => {})
  await page.waitForTimeout(800)
}

async function main() {
  if (!id) throw new Error("usage: pilot-shots.mjs <campaign-id> [prefix] [light|dark]")
  mkdirSync(SHOTS, { recursive: true })
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH ?? defaultChromium(), headless: true })
  const page = await (await browser.newContext({ viewport: { width: 1440, height: 900 }, colorScheme: theme })).newPage()
  const errors = []
  page.on("pageerror", (e) => errors.push(String(e)))
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()))
  const out = []
  try {
    await page.goto(`${BASE}/campaigns`, { waitUntil: "domcontentloaded" })
    await page.evaluate((t) => localStorage.setItem("theme", t), theme)
    for (const [slug, path] of [
      ["dashboard", `/campaigns/${id}`],
      ["organizations", `/campaigns/${id}/organizations`],
      ["leads", `/campaigns/${id}/leads`],
      ["activity", `/campaigns/${id}/activity`],
    ]) {
      await page.goto(`${BASE}${path}`, { waitUntil: "domcontentloaded" })
      await settle(page)
      const file = join(SHOTS, `${prefix}-${slug}-${theme}.png`)
      await page.screenshot({ path: file, fullPage: slug !== "dashboard" })
      out.push(file)
    }
    // First lead's detail sheet (evidence quotes + contact).
    const row = page.locator("main table tbody tr").first()
    if (await row.count()) {
      await page.goto(`${BASE}/campaigns/${id}/leads`, { waitUntil: "domcontentloaded" })
      await settle(page)
      await page.locator("main table tbody tr").first().click()
      await page.getByRole("dialog").waitFor({ timeout: 15_000 }).catch(() => {})
      await page.waitForTimeout(800)
      const file = join(SHOTS, `${prefix}-lead-sheet-${theme}.png`)
      await page.screenshot({ path: file })
      out.push(file)
    }
    console.log(out.join("\n"))
  } finally {
    const relevant = errors.filter((e) => !/Download the React DevTools|favicon/.test(e))
    if (relevant.length) console.error(`page errors: ${relevant.slice(0, 3).join(" | ")}`)
    await browser.close()
  }
}

main().catch((e) => {
  console.error(String(e).split("\n").slice(0, 4).join("\n"))
  process.exit(1)
})
