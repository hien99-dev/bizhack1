#!/usr/bin/env node
/**
 * Create, approve and start the RS pilot campaign THROUGH THE CONSOLE UI (one headless Chromium).
 * Nothing is cleaned up: the campaign is real, and a running `bizhack worker commands` will spend money
 * on it (capped by the budget below).
 *
 *   DATA_SOURCE=postgres DATABASE_URL=... npm run start -- -p 3111
 *   node scripts/pilot-create.mjs            # prints CAMPAIGN_ID=<uuid>
 *
 * Env: E2E_BASE_URL (http://127.0.0.1:3111), CHROMIUM_PATH, PILOT_NAME, PILOT_TARGET (40),
 * PILOT_BUDGET (4), PILOT_MAX_PLACES (250).
 */

import { existsSync, mkdirSync } from "node:fs"
import { homedir } from "node:os"
import { dirname, join } from "node:path"
import { fileURLToPath } from "node:url"

import { chromium } from "playwright-core"

const WEB = join(dirname(fileURLToPath(import.meta.url)), "..")
const BASE = process.env.E2E_BASE_URL ?? "http://127.0.0.1:3111"
const SHOTS = join(WEB, ".screenshots")
const NAME = process.env.PILOT_NAME ?? "Pilot RS: igraonice + hoteli, Novi Sad + Beograd"
const TARGET = process.env.PILOT_TARGET ?? "40"
const BUDGET = process.env.PILOT_BUDGET ?? "4"
const MAX_PLACES = process.env.PILOT_MAX_PLACES ?? "250"
// T1 owner / director / manager, T2 marketing / sales / events + animation / play-centre manager.
const PERSONAS = ["owner", "head", "manager", "marketing_pr", "sales", "program_events", "playroom_manager"]

function defaultChromium() {
  const root = join(homedir(), ".cache", "ms-playwright")
  for (const rel of ["chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell", "chromium-1243/chrome-linux64/chrome"]) {
    if (existsSync(join(root, rel))) return join(root, rel)
  }
  return undefined
}

async function main() {
  mkdirSync(SHOTS, { recursive: true })
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH ?? defaultChromium(), headless: true })
  const page = await (await browser.newContext({ viewport: { width: 1440, height: 900 }, colorScheme: "light" })).newPage()
  const errors = []
  page.on("pageerror", (e) => errors.push(String(e)))
  try {
    await page.goto(`${BASE}/campaigns/new?step=country`, { waitUntil: "networkidle" })
    await page.evaluate(() => localStorage.clear())
    await page.goto(`${BASE}/campaigns/new?step=country`, { waitUntil: "networkidle" })
    await page.getByRole("radio", { name: /Serbia/ }).first().click()
    await page.getByRole("button", { name: /^Next:/ }).click()

    await page.getByRole("checkbox", { name: /Play centres/ }).click()
    await page.getByRole("checkbox", { name: /Hotels/ }).click()
    // The organisations step offers a one-click "Use Beograd + Novi Sad" suggestion for RS.
    await page.getByRole("button", { name: /Use Beograd \+ Novi Sad/ }).click()
    for (const city of ["Novi Sad", "Beograd"]) await page.getByText(city, { exact: true }).first().waitFor({ timeout: 5_000 })
    await page.locator("#max_places").fill(MAX_PLACES)
    await page.screenshot({ path: join(SHOTS, "pilot-wizard-organizations-light.png") })
    await page.getByRole("button", { name: /^Next:/ }).click()

    await page.locator("#condition_text").fill("Runs events or activities for kids or families")
    await page.getByRole("button", { name: /^Next:/ }).click()

    await page.locator("#persona-head").waitFor({ timeout: 15_000 })
    await page.waitForTimeout(500) // step transition
    for (const key of PERSONAS) {
      const box = page.locator(`#persona-${key}`)
      if ((await box.count()) === 0) throw new Error(`persona ${key} is not offered by the wizard`)
      if ((await box.getAttribute("data-state")) !== "checked") await box.click()
    }
    const checked = await page.locator('[id^="persona-"][data-state="checked"]').evaluateAll((els) => els.map((e) => e.id.slice(8)))
    console.log(`personas: ${checked.join(", ")}`)
    await page.screenshot({ path: join(SHOTS, "pilot-wizard-people-light.png") })
    await page.getByRole("button", { name: /^Next:/ }).click()

    await page.locator("#lead_target").fill(TARGET)
    await page.locator("#budget_usd").fill(BUDGET)
    await page.getByRole("button", { name: /^Next:/ }).click()

    await page.locator("#name").fill(NAME)
    await page.getByRole("button", { name: /Compile spec/ }).click()
    await page.getByRole("button", { name: "Recompile" }).waitFor({ timeout: 30_000 })
    await page.screenshot({ path: join(SHOTS, "pilot-wizard-review-light.png") })
    await page.getByRole("button", { name: "Approve & start" }).first().click()
    await page.getByRole("alertdialog").getByRole("button", { name: "Approve & start" }).click()
    await page.waitForURL(/\/campaigns\/[0-9a-f-]{36}$/, { timeout: 30_000 })
    const id = page.url().split("/").pop()
    await page.getByText("Start queued").first().waitFor({ timeout: 15_000 }).catch(() => {})
    await page.screenshot({ path: join(SHOTS, "pilot-campaign-queued-light.png") })
    console.log(`CAMPAIGN_ID=${id}`)
  } catch (err) {
    await page.screenshot({ path: join(SHOTS, "pilot-failure.png") }).catch(() => {})
    console.error(String(err).split("\n").slice(0, 6).join("\n"))
    process.exitCode = 1
  } finally {
    if (errors.length) console.error(`page errors: ${errors.slice(0, 3).join(" | ")}`)
    await browser.close()
  }
}

main()
