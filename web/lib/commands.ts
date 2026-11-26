import type { CommandKind, CommandStatus, PipelineCommand } from "@/lib/types"

/**
 * Pipeline command (outbox) helpers shared by server and client code. In Postgres mode a console
 * action inserts a `command` row and the worker (`bizhack worker commands`) applies it; until then
 * the UI shows it as queued.
 */

export const COMMAND_LABEL: Record<CommandKind, string> = {
  "campaign.compile": "Compile",
  "campaign.start": "Start",
  "campaign.pause": "Pause",
  "campaign.resume": "Resume",
  "campaign.release": "Release",
  "campaign.cancel": "Mark as done",
  "org.rerun_stage": "Re-run",
}

/** Present-tense label while the worker runs the command. */
export const COMMAND_RUNNING_LABEL: Record<CommandKind, string> = {
  "campaign.compile": "Compiling",
  "campaign.start": "Starting",
  "campaign.pause": "Pausing",
  "campaign.resume": "Resuming",
  "campaign.release": "Releasing",
  "campaign.cancel": "Finishing",
  "org.rerun_stage": "Re-running",
}

export const WORKER_HINT = "The pipeline worker applies it in a moment; this page updates on its own."

export function isOpenStatus(status: CommandStatus | null | undefined): boolean {
  return status === "pending" || status === "running"
}

/** True while the command still waits for (or is being run by) the worker. */
export function isQueued(cmd: PipelineCommand | null | undefined): cmd is PipelineCommand {
  return Boolean(cmd) && isOpenStatus(cmd!.status)
}

/** "Start queued" / "Starting…" / "Start failed" / "Start done". */
export function commandStateLabel(kind: CommandKind, status: CommandStatus): string {
  if (status === "pending") return `${COMMAND_LABEL[kind]} queued`
  if (status === "running") return `${COMMAND_RUNNING_LABEL[kind]}…`
  if (status === "failed") return `${COMMAND_LABEL[kind]} failed`
  return `${COMMAND_LABEL[kind]} done`
}
