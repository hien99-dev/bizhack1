#!/usr/bin/env node
/**
 * End-to-end check of the console on Postgres (one headless Chromium, one running `next start`).
 *
 *   docker compose up -d db && (cd ../pipeline && uv run bizhack db migrate && uv run bizhack db seed-routes && uv run bizhack db seed-demo --reset)
 *   DATA_SOURCE=postgres DATABASE_URL=... npm run build && DATA_SOURCE=postgres DATABASE_URL=... npm run start -- -p 3111
 *   node scripts/e2e-postgres.mjs
 *
 * Flow: wizard → create + approve + start a Serbian play-centre/hotel campaign with areas and a
 * places cap → check the campaign / campaign_spec / command rows → toggle a provider route (and
 * back) → bulk QA-pass a lead → export CSV → light + dark screenshots at 1440px into .screenshots/.
 * DB checks run SQL through psql in the compose container (E2E_PSQL overrides the command).
 *
 * Env: E2E_BASE_URL (http://127.0.0.1:3111), CHROMIUM_PATH (Playwright's headless shell),
 * E2E_PSQL ("docker exec -i bizhack-db-1 psql -U bizhack -d bizhack").
 */

import { execFileSync } from "node:child_process"
import { mkdirSync, readFileSync, existsSync } from "node:fs"
import { homedir } from "node:os"
import { dirname, join } from "node:path"
import { fileURLToPath } from "node:url"

import { chromium } from "playwright-core"

const WEB = join(dirname(fileURLToPath(import.meta.url)), "..")
const BASE = process.env.E2E_BASE_URL ?? "http://127.0.0.1:3111"
const SHOTS = join(WEB, ".screenshots")
const PSQL = (process.env.E2E_PSQL ?? "docker exec -i bizhack-db-1 psql -U bizhack -d bizhack").split(" ")

function defaultChromium() {
  const root = join(homedir(), ".cache", "ms-playwright")
  for (const rel of ["chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell", "chromium-1243/chrome-linux64/chrome"]) {
    if (existsSync(join(root, rel))) return join(root, rel)
  }
  return undefined
}

/** Run one SQL statement, return rows as arrays of strings (psql -At, unit separator). */
function sql(query) {
  const out = execFileSync(PSQL[0], [...PSQL.slice(1), "-At", "-F", "\u001f", "-v", "ON_ERROR_STOP=1", "-c", query], { encoding: "utf8" })
  return out
    .split("\n")
    .filter(Boolean)
    .map((l) => l.split("\u001f"))
}

const results = []
function check(name, ok, detail = "") {
  results.push({ name, ok, detail })
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? `  (${detail})` : ""}`)
}

async function shot(page, name, theme) {
  await page.evaluate((t) => {
    localStorage.setItem("theme", t)
    document.documentElement.classList.toggle("dark", t === "dark")
    document.documentElement.style.colorScheme = t
  }, theme)
  await page.waitForTimeout(300)
  const file = join(SHOTS, `${name}-${theme}.png`)
  await page.screenshot({ path: file, fullPage: false })
  return file
}

/** Pages with live refresh never go network-idle: wait for streamed content to land instead. */
async function settle(page) {
  await page.locator("main h1").first().waitFor({ timeout: 20_000 })
  await page.waitForFunction(() => !document.querySelector('main [data-slot="skeleton"]'), null, { timeout: 20_000 }).catch(() => {})
  await page.waitForTimeout(600)
}

/** What the run changed in the database; undone at the end unless E2E_KEEP=1. */
const cleanup = { campaignId: null, qa: [] }

function undo() {
  if (process.env.E2E_KEEP === "1") return
  for (const [id, status, reason] of cleanup.qa) {
    sql(`update lead set qa_status = '${status}', qa_reason = ${reason ? `'${reason.replaceAll("'", "''")}'` : "null"} where id = '${id}'`)
  }
  if (cleanup.campaignId) sql(`delete from campaign where id = '${cleanup.campaignId}'`)
  console.log(`cleanup: restored ${cleanup.qa.length} leads' QA status${cleanup.campaignId ? ", deleted the e2e campaign" : ""} (E2E_KEEP=1 keeps them)`)
}

async function main() {
  mkdirSync(SHOTS, { recursive: true })
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH ?? defaultChromium(), headless: true })
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, acceptDownloads: true, colorScheme: "light" })
  const page = await context.newPage()
  const pageErrors = []
  page.on("pageerror", (e) => pageErrors.push(String(e)))
  page.on("console", (m) => {
    if (m.type() === "error") pageErrors.push(m.text())
  })

  try {
    /* 1. Wizard ------------------------------------------------------------------------------ */
    const name = `E2E RS igraonice ${Date.now().toString(36)}`
    await page.goto(`${BASE}/campaigns/new?step=country`, { waitUntil: "networkidle" })
    await page.evaluate(() => localStorage.clear())
    await page.goto(`${BASE}/campaigns/new?step=country`, { waitUntil: "networkidle" })
    await page.getByRole("radio", { name: /Serbia/ }).first().click()
    await page.getByRole("button", { name: /^Next:/ }).click()

    // Organizations: play centres + hotels, Novi Sad + Beograd, max 200 places per run.
    await page.getByRole("checkbox", { name: /Play centres/ }).click()
    await page.getByRole("checkbox", { name: /Hotels/ }).click()
    await page.getByRole("button", { name: /Pick cities|Add city/ }).click()
    await page.getByRole("option", { name: /Novi Sad/ }).click()
    await page.getByRole("option", { name: /^Beograd/ }).click()
    await page.keyboard.press("Escape")
    await page.locator("#max_places").fill("200")
    await shot(page, "wizard-organizations", "light")
    await page.getByRole("button", { name: /^Next:/ }).click()

    // Condition.
    await page.locator("#condition_text").fill("Runs events or activities for kids or families (birthday parties, workshops, animation)")
    await page.getByRole("button", { name: /^Next:/ }).click()
    // People: defaults (head, marketing / PR, programme & events) are fine.
    await page.getByRole("button", { name: /^Next:/ }).click()
    // Target & budget.
    await page.locator("#lead_target").fill("40")
    await page.locator("#budget_usd").fill("8")
    await page.getByRole("button", { name: /^Next:/ }).click()
    // Review: name, compile, approve & start.
    await page.locator("#name").fill(name)
    await page.getByRole("button", { name: /Compile spec/ }).click()
    await page.getByRole("button", { name: "Recompile" }).waitFor({ timeout: 20_000 })
    await shot(page, "wizard-review", "light")
    await page.getByRole("button", { name: "Approve & start" }).first().click()
    await page.getByRole("alertdialog").getByRole("button", { name: "Approve & start" }).click()
    await page.waitForURL(/\/campaigns\/[0-9a-f-]{36}$/, { timeout: 20_000 })
    const campaignId = page.url().split("/").pop()
    cleanup.campaignId = campaignId
    check("wizard created the campaign and navigated to it", Boolean(campaignId), campaignId)

    const [row] = sql(`select status, array_to_string(areas, '|'), coalesce(max_places::text, ''), array_to_string(icp_keys, '|'), current_spec_version, budget_usd from campaign where id = '${campaignId}'`)
    check("campaign row: approved, areas, max_places, icp_keys", row && row[0] === "approved" && row[1] === "Novi Sad|Beograd" && row[2] === "200" && row[3] === "play_centre|hotel", JSON.stringify(row))
    const specs = sql(`select version, approved_at is not null from campaign_spec where campaign_id = '${campaignId}'`)
    check("campaign_spec v1 written and approved", specs.length === 1 && specs[0][0] === "1" && specs[0][1] === "t", JSON.stringify(specs))
    const commands = sql(`select kind, status, created_by from command where campaign_id = '${campaignId}' order by created_at`)
    check(
      "command outbox: campaign.compile + campaign.start queued",
      commands.length === 2 && commands[0][0] === "campaign.compile" && commands[1][0] === "campaign.start" && commands.every((c) => c[1] === "pending"),
      JSON.stringify(commands),
    )
    await page.getByText("Start queued").first().waitFor({ timeout: 10_000 })
    check("header shows the queued start", true)
    await shot(page, "campaign-queued", "light")

    // Let a worker run it, then the open page must flip to "running" on its own (live refresh).
    // Built-in handlers only: the CLI worker would also load bizhack.campaign.commands, whose runner
    // starts real discovery (Apify / OpenRouter spend). E2E_REAL_WORKER=1 runs `bizhack worker
    // commands --once` instead. Skipped when other campaigns have pending commands (not ours to run).
    const foreign = sql(`select count(*) from command where status = 'pending' and campaign_id <> '${campaignId}'`)
    let workerRan = false
    if (Number(foreign[0][0]) > 0) {
      check("worker step skipped: other campaigns have pending commands", true, foreign[0][0])
    } else {
      const dbUrl = process.env.DATABASE_URL ?? "postgresql://bizhack:bizhack@localhost:54330/bizhack"
      const dry = [
        "import asyncio, os",
        "from bizhack.commands import CommandWorker",
        "w = CommandWorker(os.environ['DATABASE_URL'], kinds=('campaign.compile', 'campaign.start'))",
        "s = asyncio.run(w.run_once())",
        "print(s.done, s.failed)",
      ].join("\n")
      try {
        const out = execFileSync("uv", process.env.E2E_REAL_WORKER === "1" ? ["run", "bizhack", "worker", "commands", "--once"] : ["run", "python", "-I", "-c", dry], {
          cwd: join(WEB, "..", "pipeline"),
          env: { ...process.env, DATABASE_URL: dbUrl },
          encoding: "utf8",
          timeout: 120_000,
        })
        workerRan = true
        check("worker ran the queued commands", true, out.trim().split("\n").pop())
      } catch (e) {
        check("worker run", false, String(e).slice(0, 300))
      }
    }
    if (workerRan) {
      const after = sql(`select kind, status, coalesce(result->>'note', '') from command where campaign_id = '${campaignId}' order by created_at`)
      check("both commands done", after.every((c) => c[1] === "done"), JSON.stringify(after))
      await page.getByText("Start queued").first().waitFor({ state: "detached", timeout: 20_000 })
      const [st] = sql(`select status from campaign where id = '${campaignId}'`)
      const badge = await page.getByRole("main").getByText("Running", { exact: true }).first().isVisible()
      check("live refresh shows the worker's status without a reload", st?.[0] === "running" && badge, st?.[0])
      await shot(page, "campaign-after-worker", "light")
    }

    /* 2. Provider route toggle ------------------------------------------------------------------ */
    const [[routeId, before]] = sql(`select id, enabled from provider_route where adapter = 'serper' limit 1`)
    await page.goto(`${BASE}/settings/providers`, { waitUntil: "networkidle" })
    await page.getByRole("switch", { name: "Enable Serper" }).click()
    await page.getByRole("button", { name: "Save changes" }).click()
    await page.waitForTimeout(1500)
    const [[afterToggle]] = sql(`select enabled from provider_route where id = '${routeId}'`)
    check("provider route toggle persisted", afterToggle !== before, `${before} -> ${afterToggle}`)
    await page.getByRole("switch", { name: "Enable Serper" }).click()
    await page.getByRole("button", { name: "Save changes" }).click()
    await page.waitForTimeout(1500)
    const [[restored]] = sql(`select enabled from provider_route where id = '${routeId}'`)
    check("provider route toggled back", restored === before, restored)

    /* 3. Bulk QA ------------------------------------------------------------------------------- */
    await page.goto(`${BASE}/leads?qa=pending`, { waitUntil: "networkidle" })
    const boxes = page.getByRole("checkbox", { name: /^Select (?!all)/ })
    await boxes.nth(0).click()
    await boxes.nth(1).click()
    const selected = await page.evaluate(() =>
      [...document.querySelectorAll('[role="checkbox"][data-state="checked"]')].map((b) => b.closest("tr")?.getAttribute("data-row-id") ?? "").filter(Boolean),
    )
    const ids = selected.filter((x) => /^[0-9a-f-]{36}$/.test(x))
    if (ids.length) cleanup.qa = sql(`select id, qa_status, coalesce(qa_reason, '') from lead where id in (${ids.map((x) => `'${x}'`).join(",")})`)
    await page.getByRole("toolbar", { name: "Bulk actions for selected leads" }).getByRole("button", { name: "QA passed" }).click()
    await page.waitForTimeout(1500)
    const passed = ids.length ? sql(`select count(*) from lead where qa_status = 'pass' and id in (${ids.map((x) => `'${x}'`).join(",")})`) : [["0"]]
    check("bulk QA pass persisted for the selected leads", ids.length === 2 && Number(passed[0][0]) === 2, `${passed[0][0]} of ${ids.length}: ${ids.join(",")}`)

    /* 4. Export CSV -------------------------------------------------------------------------- */
    await page.goto(`${BASE}/leads`, { waitUntil: "networkidle" })
    const [download] = await Promise.all([page.waitForEvent("download", { timeout: 15_000 }), page.getByRole("button", { name: "Export CSV" }).first().click()])
    const csvPath = join(SHOTS, "export.csv")
    await download.saveAs(csvPath)
    const csv = readFileSync(csvPath, "utf8")
    const lines = csv.trim().split("\n")
    check("CSV export downloaded", lines.length > 1 && lines[0].includes("lead_id"), `${lines.length - 1} rows, ${download.suggestedFilename()}`)

    /* 5. Screenshots (light + dark, 1440px) -------------------------------------------------- */
    const [[demoId]] = sql(`select id from campaign where status = 'running' and name not like 'E2E %' order by created_at limit 1`)
    const [[sheetLead]] = sql(`select lead_id from v_lead_list where campaign_id = '${demoId}' and person_id is not null order by tier, created_at limit 1`)
    for (const theme of ["light", "dark"]) {
      await page.goto(`${BASE}/campaigns`, { waitUntil: "domcontentloaded" })
      await settle(page)
      await shot(page, "campaigns", theme)
      await page.goto(`${BASE}/campaigns/${demoId}`, { waitUntil: "domcontentloaded" })
      await settle(page)
      await shot(page, "campaign-overview", theme)
      await page.goto(`${BASE}/campaigns/${campaignId}`, { waitUntil: "domcontentloaded" })
      await settle(page)
      await shot(page, "campaign-new-running", theme)
      await page.goto(`${BASE}/leads`, { waitUntil: "domcontentloaded" })
      await settle(page)
      await shot(page, "leads", theme)
      await page.goto(`${BASE}/leads?lead=${sheetLead}`, { waitUntil: "domcontentloaded" })
      await page.getByRole("dialog").waitFor({ timeout: 15_000 })
      await page.waitForTimeout(800)
      await shot(page, "leads-sheet", theme)
      await page.keyboard.press("Escape")
    }
    check("screenshots written", true, SHOTS)
  } catch (err) {
    check("e2e flow", false, String(err).split("\n").slice(0, 4).join(" | "))
    await page.screenshot({ path: join(SHOTS, "failure.png") }).catch(() => {})
  } finally {
    const relevant = pageErrors.filter((e) => !/Download the React DevTools|favicon/.test(e))
    check("no page errors in the browser console", relevant.length === 0, relevant.slice(0, 3).join(" | "))
    await browser.close()
    undo()
  }

  const failed = results.filter((r) => !r.ok)
  console.log(`\n${results.length - failed.length}/${results.length} checks passed`)
  process.exit(failed.length ? 1 : 0)
}

main()
