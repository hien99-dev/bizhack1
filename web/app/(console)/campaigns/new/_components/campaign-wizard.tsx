"use client"

import { zodResolver } from "@hookform/resolvers/zod"
import { ArrowLeft, ArrowRight, CopyPlus, History, Play, RotateCcw, Save } from "lucide-react"
import Link from "next/link"
import { useRouter, useSearchParams } from "next/navigation"
import { useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react"
import { FormProvider, useForm, useWatch } from "react-hook-form"
import { toast } from "sonner"

import { ConfirmDialog } from "@/components/app/confirm-dialog"
import { KeyboardShortcut } from "@/components/app/keyboard-shortcut"
import { Button } from "@/components/ui/button"
import { Spinner } from "@/components/ui/spinner"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { findArea, findCountry, getCountry } from "@/lib/countries"
import { compileSpecPreviewAction, createCampaignAction, updateCampaignStatusAction } from "@/lib/data/actions"
import { formatRelative, formatUsd } from "@/lib/format"
import { icpLabel } from "@/lib/seed/icps"
import type { AppSettings, CountryPack, IcpDef, PersonaDef } from "@/lib/types"
import { cn } from "@/lib/utils"

import type { IcpUniverse } from "../actions"
import type { ForecastActions } from "./forecast-panel"
import { StepCondition } from "./step-condition"
import { StepCountry } from "./step-country"
import { StepAreas } from "./step-areas"
import { StepIcps } from "./step-icps"
import { StepPeople } from "./step-people"
import { StepReview, type CompileState } from "./step-review"
import { StepTarget } from "./step-target"
import { useIcpBreakdown, useUniverseEstimate } from "./use-universe"
import {
  compileKey,
  defaultValues,
  firstInvalidStep,
  isStepValid,
  LAST_STEP,
  sanitizeDraft,
  STEP_FIELDS,
  stepIndex,
  STEPS,
  suggestName,
  toCampaignInput,
  wizardSchema,
  type StepSlug,
  type WizardValues,
} from "./wizard-model"
import { WizardStepper } from "./wizard-stepper"
import { WizardSummary } from "./wizard-summary"
import { StepHeader } from "./wizard-ui"

const DRAFT_KEY = "bizhack:new-campaign-draft:v1"

interface StoredDraft {
  values: Partial<WizardValues>
  step: StepSlug
  saved_at: number
}

/* localStorage as an external store (read during render without effects or hydration mismatch). */
const subscribeStorage = (cb: () => void) => {
  window.addEventListener("storage", cb)
  return () => window.removeEventListener("storage", cb)
}
const readDraftRaw = () => {
  try {
    return window.localStorage.getItem(DRAFT_KEY)
  } catch {
    return null
  }
}

function parseDraft(raw: string | null): StoredDraft | null {
  if (!raw) return null
  try {
    const d = JSON.parse(raw) as StoredDraft
    return d && typeof d === "object" && d.values ? d : null
  } catch {
    return null
  }
}

function writeDraft(d: StoredDraft | null) {
  try {
    if (d) window.localStorage.setItem(DRAFT_KEY, JSON.stringify(d))
    else window.localStorage.removeItem(DRAFT_KEY)
  } catch {
    // Storage full or disabled: the wizard still works, it just won't survive a reload.
  }
}

const STEP_COPY: Record<StepSlug, { description: string }> = {
  country: { description: "Each country pack brings its languages and scripts, registries, keyword lexicon and local job titles." },
  organizations: { description: "Pick the kinds of organisations to look for. Counts come from registries, maps and OpenStreetMap." },
  condition: { description: "Describe what makes an organisation a fit. An LLM judges each one against it, quoting verbatim evidence." },
  people: { description: "Choose who to find at each qualified organisation. Titles are matched in the local language." },
  target: { description: "Set how many leads you need and what you are willing to spend. The forecast updates as you type." },
  review: { description: "Check your choices, compile the spec and save it as a draft, or approve it and start right away." },
}

export interface CampaignWizardProps {
  countries: CountryPack[]
  icps: IcpDef[]
  personas: PersonaDef[]
  settings: AppSettings | null
  /** Prefilled values (duplicate) or defaults. */
  initialValues: WizardValues
  /** Name of the campaign being duplicated, if any. */
  duplicateOf: { id: string; name: string } | null
  initialBreakdown: { country: WizardValues["country"]; data: IcpUniverse[] } | null
  /** Set when ?from= pointed at a campaign that doesn't exist. */
  missingSource?: boolean
}

export function CampaignWizard({ countries, icps, personas, settings, initialValues, duplicateOf, initialBreakdown, missingSource }: CampaignWizardProps) {
  const router = useRouter()
  const searchParams = useSearchParams()
  const form = useForm<WizardValues>({
    resolver: zodResolver(wizardSchema),
    defaultValues: initialValues,
    mode: "onTouched",
    reValidateMode: "onChange",
  })
  const { control, setValue, getValues, trigger, reset } = form
  const values = useWatch({ control }) as WizardValues

  /* Step state: the URL (?step=…) is the source of truth, clamped to the first incomplete step. */
  const complete = STEPS.map((s) => isStepValid(s.slug, values))
  const reachable = Math.min(firstInvalidStep(values), LAST_STEP)
  const step = Math.min(stepIndex(searchParams.get("step")), reachable)
  const slug = STEPS[step].slug

  const [anim, setAnim] = useState({ step, dir: 0 })
  if (anim.step !== step) setAnim({ step, dir: step > anim.step ? 1 : -1 })

  const goTo = (i: number, mode: "push" | "replace" = "push") => {
    const target = Math.max(0, Math.min(LAST_STEP, i))
    const params = new URLSearchParams(window.location.search)
    params.set("step", STEPS[target].slug)
    const url = `?${params.toString()}`
    if (mode === "push") window.history.pushState(null, "", url)
    else window.history.replaceState(null, "", url)
  }
  const goToSlug = (s: StepSlug) => goTo(STEPS.findIndex((x) => x.slug === s))

  /* Focus + announce on step change (not on first render). */
  const stepRef = useRef<HTMLDivElement>(null)
  const rootRef = useRef<HTMLDivElement>(null)
  const shownStep = useRef(step)
  useEffect(() => {
    if (shownStep.current === step) return
    shownStep.current = step
    const el = stepRef.current
    if (!el) return
    const target = el.querySelector<HTMLElement>("[data-step-autofocus]") ?? el.querySelector<HTMLElement>("[data-step-heading]")
    target?.focus({ preventScroll: true })
    const top = rootRef.current?.getBoundingClientRect().top ?? 0
    if (top < 0) rootRef.current?.scrollIntoView({ block: "start", behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" })
  }, [step])

  /* Auto-name until the user edits the name. */
  const nameEdited = useRef(Boolean(duplicateOf))
  const autoName = suggestName(values.country, values.icp_keys ?? [])
  const lastAutoName = useRef(autoName)
  useEffect(() => {
    if (autoName === lastAutoName.current) return
    lastAutoName.current = autoName
    if (!nameEdited.current) setValue("name", autoName, { shouldValidate: form.formState.isSubmitted })
  }, [autoName, setValue, form])

  /* A country change drops the previous pack's cities from the discovery areas. */
  const prevCountry = useRef(values.country)
  useEffect(() => {
    const prev = prevCountry.current
    if (prev === values.country) return
    prevCountry.current = values.country
    const areas = getValues("areas") ?? []
    const kept = areas.filter((a) => !findArea(prev, a) || findArea(values.country, a))
    if (kept.length !== areas.length) setValue("areas", kept, { shouldDirty: true })
  }, [values.country, getValues, setValue])

  /* Data. */
  const estimate = useUniverseEstimate(values.country, values.icp_keys ?? [])
  const breakdown = useIcpBreakdown(values.country, initialBreakdown ?? undefined)

  const [compile, setCompile] = useState<CompileState>({ status: "idle" })
  const [submitting, setSubmitting] = useState<null | "draft" | "start">(null)
  const [submitError, setSubmitError] = useState<string | null>(null)
  const [confirmStart, setConfirmStart] = useState(false)

  /* Local draft (survives reloads). */
  const initialJson = useMemo(() => JSON.stringify(initialValues), [initialValues])
  const valuesJson = JSON.stringify(values)
  const dirty = valuesJson !== initialJson
  const storedRaw = useSyncExternalStore(subscribeStorage, readDraftRaw, () => null)
  const [draftHandled, setDraftHandled] = useState(false)
  const storedDraft = !duplicateOf && !dirty && !draftHandled ? parseDraft(storedRaw) : null
  const showDraftBanner = Boolean(storedDraft && JSON.stringify({ ...initialValues, ...storedDraft.values }) !== initialJson)
  const completed = useRef(false)
  const draftSummary = storedDraft
    ? [findCountry(storedDraft.values.country)?.name, Array.isArray(storedDraft.values.icp_keys) ? storedDraft.values.icp_keys.slice(0, 2).map(icpLabel).join(", ") : null]
        .filter(Boolean)
        .join(" · ")
    : ""

  useEffect(() => {
    if (!dirty || completed.current) return
    const t = setTimeout(() => writeDraft({ values: JSON.parse(valuesJson) as WizardValues, step: slug, saved_at: Date.now() }), 400)
    return () => clearTimeout(t)
  }, [dirty, valuesJson, slug])

  const restoreDraft = () => {
    if (!storedDraft) return
    const merged = sanitizeDraft(storedDraft.values, initialValues)
    nameEdited.current = merged.name !== suggestName(merged.country, merged.icp_keys)
    lastAutoName.current = suggestName(merged.country, merged.icp_keys)
    reset(merged, { keepDefaultValues: true })
    setDraftHandled(true)
    goTo(stepIndex(storedDraft.step), "replace")
    toast.success("Draft restored")
  }
  const discardDraft = () => {
    writeDraft(null)
    setDraftHandled(true)
  }
  const startOver = () => {
    const fresh = defaultValues(settings)
    fresh.name = suggestName(fresh.country, fresh.icp_keys)
    nameEdited.current = false
    lastAutoName.current = fresh.name
    reset(fresh)
    writeDraft(null)
    setDraftHandled(true)
    setCompile({ status: "idle" })
    setSubmitError(null)
    goTo(0, "replace")
    if (duplicateOf) router.replace("/campaigns/new?step=country")
  }

  /* Compile. */
  const currentKey = compileKey(values)
  const compileStale = compile.status === "done" && compile.key !== currentKey
  const compileReady = compile.status === "done" && !compileStale

  async function validateAll(): Promise<boolean> {
    const ok = await trigger()
    if (!ok) {
      const first = firstInvalidStep(getValues())
      if (first < step) {
        goTo(first)
        toast.error(`Finish “${STEPS[first].title}” first`)
      } else focusFirstError()
    }
    return ok
  }

  async function runCompile() {
    if (compile.status === "loading") return
    if (!(await validateAll())) return
    const v = getValues()
    const key = compileKey(v)
    setCompile({ status: "loading", key })
    const res = await compileSpecPreviewAction(toCampaignInput(v))
    setCompile(res.ok ? { status: "done", key, spec: res.data } : { status: "error", key, error: res.error })
    if (!res.ok) toast.error("Compile failed", { description: res.error })
  }

  /* Save / start. */
  async function create(): Promise<string | null> {
    setSubmitError(null)
    const res = await createCampaignAction(toCampaignInput(getValues(), { duplicatedFrom: duplicateOf?.id ?? null }))
    if (!res.ok) {
      setSubmitError(res.error)
      toast.error("Couldn't save the campaign", { description: res.error })
      return null
    }
    return res.data.id
  }

  function finish(id: string) {
    completed.current = true
    writeDraft(null)
    router.push(`/campaigns/${id}`)
  }

  async function saveDraft() {
    if (submitting) return
    if (!(await validateAll())) return
    setSubmitting("draft")
    const id = await create()
    if (!id) {
      setSubmitting(null)
      return
    }
    toast.success("Draft saved", { description: `${getValues().name} · spec v1 compiled. Approve it when you're ready.` })
    finish(id)
  }

  async function approveAndStart(): Promise<boolean> {
    setSubmitting("start")
    const id = await create()
    if (!id) {
      setSubmitting(null)
      return false
    }
    const approved = await updateCampaignStatusAction(id, "approved")
    const started = approved.ok ? await updateCampaignStatusAction(id, "running") : approved
    if (started.ok && started.data.command && started.data.command.status !== "done") {
      toast.success("Campaign approved, start queued", {
        description: `The pipeline worker picks up ${getValues().name} and starts discovery in ${getCountry(getValues().country).name}.`,
      })
    } else if (started.ok) {
      toast.success("Campaign started", { description: `${getValues().name} is discovering organisations in ${getCountry(getValues().country).name}.` })
    } else {
      toast.warning("Saved, but not started", { description: `${started.error} The campaign is saved${approved.ok ? " and approved" : " as a draft"}.` })
    }
    finish(id)
    return true
  }

  async function requestStart() {
    if (submitting) return
    if (!(await validateAll())) return
    if (!compileReady) {
      toast.info("Compile the spec first", { description: "Review the compiled spec before approving." })
      return
    }
    setConfirmStart(true)
  }

  /* Navigation. */
  function focusFirstError() {
    requestAnimationFrame(() => {
      const el = stepRef.current?.querySelector<HTMLElement>("[aria-invalid=true], [role=alert]")
      if (!el) return
      el.scrollIntoView({ block: "center", behavior: "smooth" })
      if (el.matches("input,textarea,button,[tabindex]")) el.focus({ preventScroll: true })
    })
  }

  async function next() {
    if (step >= LAST_STEP) return
    const ok = await trigger(STEP_FIELDS[slug], { shouldFocus: true })
    if (!ok) {
      focusFirstError()
      return
    }
    goTo(step + 1)
  }
  const back = () => goTo(step - 1)

  function onKeyDown(e: React.KeyboardEvent<HTMLFormElement>) {
    if (e.key !== "Enter" || e.nativeEvent.isComposing || e.shiftKey || e.altKey) return
    const t = e.target as HTMLElement
    const mod = e.metaKey || e.ctrlKey
    if (t.closest("[role=listbox],[role=menu],[role=dialog],[cmdk-root],[data-slot=popover-content],[data-slot=select-content]")) return
    const role = t.getAttribute("role")
    if (role === "combobox") return
    if (t.tagName === "TEXTAREA" && !mod) return
    const nativeButton = (t.tagName === "BUTTON" || t.tagName === "A") && role !== "radio" && role !== "checkbox"
    if (nativeButton && !mod) return
    e.preventDefault()
    if (step === LAST_STEP) {
      if (!compileReady) void runCompile()
      return
    }
    void next()
  }

  const forecastActions: ForecastActions = {
    addIcp: (key) => {
      const cur = getValues("icp_keys")
      if (cur.includes(key)) return
      setValue("icp_keys", [...cur, key], { shouldDirty: true, shouldValidate: true })
      toast.success(`Added ${icpLabel(key).toLowerCase()}`)
    },
    setRecency: (m) => {
      setValue("recency_months", m, { shouldDirty: true })
      toast.success(`Recency window set to ${m} months`)
    },
    setMinTier: (t) => setValue("min_contact_tier", t, { shouldDirty: true }),
    setTarget: (n) => setValue("lead_target", n, { shouldDirty: true, shouldValidate: true }),
    setBudget: (n) => setValue("budget_usd", n, { shouldDirty: true, shouldValidate: true }),
    enableSocialRescue: () => setValue("levers.social_rescue", true, { shouldDirty: true }),
    goToStep: goToSlug,
  }

  const nextStep = STEPS[step + 1]
  const pack = getCountry(values.country)

  return (
    <FormProvider {...form}>
      <div ref={rootRef} className="@container scroll-mt-16">
        <p className="sr-only" aria-live="polite">
          Step {step + 1} of {STEPS.length}: {STEPS[step].title}
        </p>

        {missingSource && !dirty && (
          <div role="status" className="mb-5 flex items-center gap-3 rounded-lg border border-dashed px-4 py-3 text-sm text-muted-foreground">
            <CopyPlus aria-hidden className="size-4 shrink-0" />
            The campaign you wanted to duplicate wasn’t found, so the wizard starts from scratch.
          </div>
        )}

        {(showDraftBanner || duplicateOf) && (
          <div className="mb-5 flex flex-wrap items-center gap-3 rounded-lg border bg-brand-soft/40 px-4 py-3 text-sm">
            {duplicateOf ? (
              <>
                <CopyPlus aria-hidden className="size-4 shrink-0 text-brand" />
                <span className="min-w-0 flex-1">
                  Duplicating <span className="font-medium">{duplicateOf.name}</span>. Every setting is copied; review and adjust before saving.
                </span>
                <Button type="button" variant="ghost" size="sm" onClick={startOver}>
                  Start from scratch
                </Button>
              </>
            ) : (
              <>
                <History aria-hidden className="size-4 shrink-0 text-brand" />
                <span className="min-w-0 flex-1">
                  You have an unsaved campaign draft{storedDraft ? ` from ${formatRelative(storedDraft.saved_at)}` : ""}
                  {draftSummary ? ` (${draftSummary})` : ""}.
                </span>
                <Button type="button" variant="ghost" size="sm" onClick={discardDraft}>
                  Discard
                </Button>
                <Button type="button" size="sm" onClick={restoreDraft}>
                  Restore draft
                </Button>
              </>
            )}
          </div>
        )}

        <div className="grid items-start gap-6 @4xl:grid-cols-[minmax(0,1fr)_17.5rem] @6xl:grid-cols-[minmax(0,1fr)_19rem]">
          <form noValidate onSubmit={(e) => e.preventDefault()} onKeyDown={onKeyDown} aria-label="New campaign" className="@container flex min-w-0 flex-col">
            <div className="flex flex-col gap-3">
              <WizardStepper current={step} reachable={reachable} complete={complete} onSelect={(i) => goTo(i)} />
            </div>

            <div
              key={step}
              ref={stepRef}
              className={cn(
                "mt-6 flex flex-col gap-6",
                anim.dir !== 0 && "motion-safe:animate-in motion-safe:fade-in-0 motion-safe:duration-300 motion-safe:ease-out",
                anim.dir > 0 && "motion-safe:slide-in-from-right-3",
                anim.dir < 0 && "motion-safe:slide-in-from-left-3",
              )}
            >
              <StepHeader
                index={step}
                total={STEPS.length}
                title={slug === "country" ? "Which country?" : STEPS[step].title}
                description={STEP_COPY[slug].description}
                aside={
                  slug !== "country" ? (
                    <span className="inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs text-muted-foreground">
                      <span aria-hidden>{pack.flag}</span>
                      {pack.name}
                    </span>
                  ) : undefined
                }
              />
              {slug === "country" && <StepCountry countries={countries} />}
              {slug === "organizations" && (
                <>
                  <StepIcps icps={icps} breakdown={breakdown} estimate={estimate} />
                  <StepAreas />
                </>
              )}
              {slug === "condition" && <StepCondition />}
              {slug === "people" && <StepPeople personas={personas} />}
              {slug === "target" && <StepTarget estimate={estimate} breakdown={breakdown.data} actions={forecastActions} />}
              {slug === "review" && (
                <StepReview
                  compile={compile}
                  compileStale={compileStale}
                  onCompile={() => void runCompile()}
                  onEdit={goToSlug}
                  submitError={submitError}
                />
              )}
            </div>

            <div className="sticky bottom-0 z-10 mt-8 -mb-6 border-t bg-background/90 py-3 backdrop-blur supports-[backdrop-filter]:bg-background/75">
              <div className="flex flex-wrap items-center gap-2">
                {step === 0 ? (
                  <Button type="button" variant="ghost" asChild>
                    <Link href="/campaigns">Cancel</Link>
                  </Button>
                ) : (
                  <Button type="button" variant="ghost" onClick={back} disabled={Boolean(submitting)}>
                    <ArrowLeft aria-hidden />
                    Back
                  </Button>
                )}
                {dirty && !duplicateOf && (
                  <ConfirmDialog
                    trigger={
                      <Button type="button" variant="ghost" size="sm" className="text-muted-foreground" disabled={Boolean(submitting)}>
                        <RotateCcw aria-hidden />
                        Start over
                      </Button>
                    }
                    title="Start over?"
                    description="This clears every choice in the wizard and the draft saved in this browser."
                    confirmLabel="Clear and start over"
                    destructive
                    onConfirm={startOver}
                  />
                )}
                <span className="ml-auto hidden items-center gap-1.5 text-xs text-muted-foreground @xl:flex">
                  {step < LAST_STEP ? (
                    <>
                      <KeyboardShortcut keys="enter" /> to continue
                    </>
                  ) : !compileReady ? (
                    <>
                      <KeyboardShortcut keys="enter" /> to compile
                    </>
                  ) : dirty ? (
                    "Draft saved in this browser"
                  ) : null}
                </span>
                {step < LAST_STEP ? (
                  <Button type="button" onClick={() => void next()} className="ml-auto @xl:ml-2">
                    Next: {nextStep?.short}
                    <ArrowRight aria-hidden />
                  </Button>
                ) : (
                  <div className="ml-auto flex items-center gap-2 @xl:ml-2">
                    <Button type="button" variant="outline" onClick={() => void saveDraft()} disabled={Boolean(submitting)}>
                      {submitting === "draft" ? <Spinner /> : <Save aria-hidden />}
                      Save as draft
                    </Button>
                    <Tooltip>
                      <TooltipTrigger asChild>
                        <span tabIndex={compileReady ? -1 : 0} className="inline-flex rounded-md outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50">
                          <Button type="button" onClick={() => void requestStart()} disabled={Boolean(submitting) || !compileReady} className="disabled:pointer-events-none">
                            {submitting === "start" ? <Spinner /> : <Play aria-hidden />}
                            Approve & start
                          </Button>
                        </span>
                      </TooltipTrigger>
                      {!compileReady && <TooltipContent>{compileStale ? "Recompile the spec first" : "Compile and review the spec first"}</TooltipContent>}
                    </Tooltip>
                  </div>
                )}
              </div>
            </div>
          </form>

          <aside className="hidden @4xl:block @4xl:self-stretch" aria-label="Summary">
            <div className="sticky top-16">
              <WizardSummary estimate={estimate} current={step} reachable={reachable} onEdit={goToSlug} />
            </div>
          </aside>
        </div>
      </div>

      <ConfirmDialog
        open={confirmStart}
        onOpenChange={setConfirmStart}
        title="Approve the spec and start?"
        description={
          <>
            BizHack starts discovery in {pack.name} right away and can spend up to <span className="font-medium text-foreground">{formatUsd(values.budget_usd)}</span>. Nothing is sent to anyone; you can pause at any time.
          </>
        }
        confirmLabel="Approve & start"
        onConfirm={approveAndStart}
      />
    </FormProvider>
  )
}
