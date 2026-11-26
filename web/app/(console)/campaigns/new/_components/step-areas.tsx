"use client"

import { Check, MapPin, Plus, X } from "lucide-react"
import { useState } from "react"
import { Controller, useFormContext, useWatch } from "react-hook-form"

import { Button } from "@/components/ui/button"
import { Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList, CommandSeparator } from "@/components/ui/command"
import { Input } from "@/components/ui/input"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { areaLabel, countryLang, findArea, getCountry } from "@/lib/countries"
import { foldForMatch } from "@/lib/translit"
import type { CountryArea } from "@/lib/types"
import { cn } from "@/lib/utils"

import { MAX_AREAS, type WizardValues } from "./wizard-model"
import { FieldHeading, InlineError } from "./wizard-ui"

/**
 * Organizations step, part 2: where S1 discovery searches. Cities come from the country pack
 * (countries.yaml areas, largest first); a town that is not listed can be added as typed (the
 * pipeline searches it by name). Empty = the whole country. `max_places` caps each Maps run.
 */
export function StepAreas() {
  const { control, setValue, formState } = useFormContext<WizardValues>()
  const country = useWatch({ control, name: "country" })
  const areas = useWatch({ control, name: "areas" }) ?? []
  const pack = getCountry(country)
  const lang = countryLang(country, pack.primary_script)
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState("")

  const update = (next: string[]) => setValue("areas", next, { shouldDirty: true, shouldTouch: true, shouldValidate: true })
  const selectedKeys = new Set(areas.map((a) => findArea(country, a)?.key ?? `typed:${foldForMatch(a)}`))
  const atMax = areas.length >= MAX_AREAS
  const toggle = (a: CountryArea) => {
    if (selectedKeys.has(a.key)) update(areas.filter((x) => findArea(country, x)?.key !== a.key))
    else if (!atMax) update([...areas, a.latn])
  }
  const typed = query.trim().replace(/\s+/g, " ")
  const typedKnown = typed ? findArea(country, typed) : undefined
  const typedAlready = typed && areas.some((a) => foldForMatch(a) === foldForMatch(typed))
  const canAddTyped = Boolean(typed) && !typedKnown && !typedAlready && !atMax && typed.length <= 80
  const error = formState.errors.areas?.message ?? formState.errors.areas?.root?.message

  return (
    <section aria-labelledby="areas-title" className="flex flex-col gap-4 rounded-lg border bg-card p-4">
      <div className="flex flex-col gap-1">
        <FieldHeading id="areas-title" hint="One Google Maps run per area and organisation type">
          Discovery area
        </FieldHeading>
        <p className="text-sm text-muted-foreground">
          Search all of {pack.name}, or only the cities you pick. Registries and open data still cover the whole country.
        </p>
      </div>

      <div className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Selected areas">
          {areas.length === 0 ? (
            <span className="inline-flex h-7 items-center gap-1.5 rounded-md border border-dashed px-2.5 text-sm text-muted-foreground">
              <MapPin aria-hidden className="size-3.5" />
              Whole country
            </span>
          ) : (
            areas.map((a) => {
              const known = findArea(country, a)
              return (
                <span key={a} className="inline-flex h-7 items-center gap-1 rounded-md border bg-brand-soft/50 pr-0.5 pl-2.5 text-sm">
                  <span>{areaLabel(country, a)}</span>
                  {known && known.native !== known.latn && (
                    <span lang={lang} className="text-xs text-muted-foreground">
                      {known.native}
                    </span>
                  )}
                  {!known && <span className="text-xs text-muted-foreground">(as typed)</span>}
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    className="size-6 text-muted-foreground hover:text-foreground"
                    aria-label={`Remove ${areaLabel(country, a)}`}
                    onClick={() => update(areas.filter((x) => x !== a))}
                  >
                    <X aria-hidden className="size-3.5" />
                  </Button>
                </span>
              )
            })
          )}
          <Popover
            open={open}
            onOpenChange={(o) => {
              setOpen(o)
              if (!o) setQuery("")
            }}
          >
            <PopoverTrigger asChild>
              <Button type="button" variant="outline" size="sm" className="h-7" aria-haspopup="listbox" disabled={atMax && !open}>
                <Plus aria-hidden />
                {areas.length ? "Add city" : "Pick cities"}
              </Button>
            </PopoverTrigger>
            <PopoverContent className="w-72 p-0" align="start">
              <Command
                filter={(value, search) => {
                  const q = foldForMatch(search)
                  return !q || foldForMatch(value).includes(q) ? 1 : 0
                }}
              >
                <CommandInput placeholder={`Search ${pack.name} cities…`} aria-label="Search cities" value={query} onValueChange={setQuery} />
                <CommandList className="max-h-72">
                  <CommandEmpty>{canAddTyped ? "Not in the country pack." : "No matching city."}</CommandEmpty>
                  <CommandGroup heading={`${pack.name} · largest first`}>
                    {pack.areas.map((a) => {
                      const checked = selectedKeys.has(a.key)
                      return (
                        <CommandItem
                          key={a.key}
                          value={[a.latn, a.native, a.en, ...a.alt, a.key].join(" ")}
                          onSelect={() => toggle(a)}
                          disabled={!checked && atMax}
                          data-checked={checked || undefined}
                        >
                          <span
                            aria-hidden
                            className={cn(
                              "flex size-4 items-center justify-center rounded-[4px] border",
                              checked ? "border-primary bg-primary text-primary-foreground" : "border-input",
                            )}
                          >
                            {checked && <Check className="size-3 text-primary-foreground" />}
                          </span>
                          <span className="flex min-w-0 flex-1 items-baseline gap-1.5">
                            <span className="truncate">{a.latn}</span>
                            {a.native !== a.latn && (
                              <span lang={lang} className="truncate text-xs text-muted-foreground">
                                {a.native}
                              </span>
                            )}
                            {checked && <span className="sr-only"> (selected)</span>}
                          </span>
                        </CommandItem>
                      )
                    })}
                  </CommandGroup>
                  {canAddTyped && (
                    <>
                      <CommandSeparator />
                      <CommandGroup>
                        <CommandItem
                          value={`__typed__ ${typed}`}
                          onSelect={() => {
                            update([...areas, typed])
                            setQuery("")
                          }}
                        >
                          <Plus aria-hidden />
                          Add “{typed}” as typed
                        </CommandItem>
                      </CommandGroup>
                    </>
                  )}
                </CommandList>
              </Command>
            </PopoverContent>
          </Popover>
          {areas.length === 0 && pack.areas.length >= 2 && (
            <Button type="button" variant="ghost" size="sm" className="h-7 text-muted-foreground" onClick={() => update(pack.areas.slice(0, 2).map((a) => a.latn))}>
              Use {pack.areas[0].latn} + {pack.areas[1].latn}
            </Button>
          )}
          {areas.length > 0 && (
            <Button type="button" variant="ghost" size="sm" className="h-7 text-muted-foreground" onClick={() => update([])}>
              Whole country instead
            </Button>
          )}
        </div>
        <p className="text-xs text-muted-foreground tabular-nums" aria-live="polite">
          {areas.length ? `${areas.length} of ${MAX_AREAS} areas` : `${pack.areas.length} cities in the ${pack.name} pack`}
        </p>
        <InlineError message={error} />
      </div>

      <Controller
        control={control}
        name="max_places"
        render={({ field, fieldState }) => (
          <div className="flex flex-col gap-1.5">
            <FieldHeading hint="Leave empty for no cap; the discovery budget still applies">
              <label htmlFor="max_places">Max places per run</label>
            </FieldHeading>
            <div className="flex items-center gap-2">
              <Input
                id="max_places"
                type="number"
                inputMode="numeric"
                min={1}
                max={100_000}
                step={50}
                placeholder="No cap"
                className="w-36 tabular-nums"
                aria-invalid={Boolean(fieldState.error) || undefined}
                aria-describedby="max_places_hint"
                value={field.value ?? ""}
                onBlur={field.onBlur}
                ref={field.ref}
                onChange={(e) => {
                  const raw = e.target.value
                  field.onChange(raw === "" ? null : Number(raw))
                }}
              />
              {field.value !== null && (
                <Button type="button" variant="ghost" size="sm" className="text-muted-foreground" onClick={() => field.onChange(null)}>
                  No cap
                </Button>
              )}
            </div>
            <p id="max_places_hint" className="text-xs text-muted-foreground">
              Each Google Maps run (one area × one organisation type) stops after this many places. Filtered rows aren&apos;t billed.
            </p>
            <InlineError message={fieldState.error?.message} />
          </div>
        )}
      />
    </section>
  )
}
