import { Badge, type Tone } from "./Badge";

/**
 * One status vocabulary for the whole app (style guide p.3). Colour is always paired with text.
 * Confirmed = success · Verify = warning · Failed = danger · AI-extracted = neutral · Edited = info.
 */
export const STATUS: Record<string, [string, Tone]> = {
  // proposals
  draft: ["Draft", "neutral"], processing: ["Processing", "info"], ready: ["Ready", "success"],
  attention: ["Attention", "warning"], archived: ["Archived", "neutral"],
  // jobs / processing steps
  queued: ["Queued", "neutral"], running: ["Running", "info"], done: ["Done", "success"],
  failed: ["Failed", "danger"], skipped: ["Skipped", "neutral"], cancelled: ["Cancelled", "neutral"],
  pending: ["Pending", "neutral"],
  // extracted values (FR-10)
  ai: ["AI-extracted", "neutral"], edited: ["Edited", "info"], confirmed: ["Confirmed", "success"],
  added: ["Added", "info"], verify: ["Verify", "warning"], conflict: ["Conflict", "warning"],
  not_found: ["Not found in RFP", "warning"], superseded: ["Superseded", "neutral"], ai_changed: ["New AI value", "warning"],
  // answers (FR-21)
  answered: ["Answered", "success"], partial: ["Partially answered", "warning"], reviewed: ["Reviewed", "success"],
  // documents
  ok: ["OK", "success"], low_text: ["Low text", "warning"], no_text: ["No text", "warning"],
  // case studies / matching
  active: ["Active", "success"], review: ["Needs review", "warning"], duplicate: ["Duplicate", "neutral"],
  version_conflict: ["Version conflict", "warning"], suggested: ["Suggested", "neutral"],
  mapped: ["Mapped", "success"], dismissed: ["Dismissed", "neutral"], new: ["New", "info"],
  confidential: ["Confidential", "warning"], auto_duplicate: ["Duplicate removed", "neutral"],
  accepted: ["Accepted", "success"], rejected: ["Rejected", "neutral"],
};

export function StatusBadge({ status, label }: { status: string; label?: string }) {
  const [text, tone] = STATUS[status] ?? [status, "neutral" as Tone];
  return <Badge tone={tone}>{label ?? text}</Badge>;
}
