import { Plus } from "lucide-react"
import Link from "next/link"

import { KeyboardShortcut } from "@/components/app/keyboard-shortcut"
import { Button } from "@/components/ui/button"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"

/**
 * Primary "New campaign" action. The global shortcut is C (handled by the command palette
 * provider): browsers reserve ⌘N / Ctrl+N for a new window, so a page can't claim it.
 */
export function NewCampaignButton({ size = "default" }: { size?: "default" | "sm" }) {
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Button asChild size={size}>
          <Link href="/campaigns/new" aria-keyshortcuts="c">
            <Plus aria-hidden />
            New campaign
          </Link>
        </Button>
      </TooltipTrigger>
      <TooltipContent className="flex items-center gap-2">
        Create a campaign <KeyboardShortcut keys="c" />
      </TooltipContent>
    </Tooltip>
  )
}
