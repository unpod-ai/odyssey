/**
 * What each trainability rule means, in a curator's words. The codes come
 * from `odyssey.fold.explain_trainable_status`; this is the only place the
 * dashboard spells them out.
 */

export type Tone = "success" | "danger" | "neutral" | "warning";

export const REASONS: Record<string, { label: string; detail: string; tone: Tone }> = {
  assistant_default: {
    label: "Agent reply",
    detail: "An assistant turn with no signal against it: trained on by default.",
    tone: "success",
  },
  thumbs_up: {
    label: "Thumbs up",
    detail: "A human approved this turn, so it is trained on.",
    tone: "success",
  },
  thumbs_down: {
    label: "Thumbs down",
    detail: "A human rejected this turn and nothing replaced it: excluded.",
    tone: "danger",
  },
  superseded: {
    label: "Superseded",
    detail: "Regenerated or edited. Excluded from SFT, kept as the rejected side of a DPO pair.",
    tone: "warning",
  },
  interrupted: {
    label: "Interrupted",
    detail: "The caller barged in and the agent stopped mid-reply: training on it would teach truncation.",
    tone: "danger",
  },
  summarization_boundary: {
    label: "Summary",
    detail: "A context-compaction artifact, not a real turn.",
    tone: "neutral",
  },
  context_role: {
    label: "Context",
    detail: "System, user and tool turns are what the model reads, not what it learns to write.",
    tone: "neutral",
  },
};

export function reasonLabel(code: string | null | undefined): string {
  if (!code) return "—";
  return REASONS[code]?.label ?? code;
}

export function reasonDetail(code: string | null | undefined): string {
  if (!code) return "";
  return REASONS[code]?.detail ?? "";
}

export function statusTone(status: string): Tone {
  if (status === "trainable") return "success";
  if (status === "superseded") return "warning";
  if (status === "not_trainable") return "danger";
  return "neutral";
}

export const INCOMPLETE: Record<string, string> = {
  no_terminal: "No terminal event (still running, or the process died)",
  missing_seq: "A gap in seq (an event was lost on the way)",
  writer_conflict: "Two processes wrote one journey",
  other: "Other",
};
