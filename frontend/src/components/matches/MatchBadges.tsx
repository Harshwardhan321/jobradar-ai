import { ActionState, ConfidenceTier, EligibilityStatus } from "../../types";

interface BadgeStyle {
  bg: string;
  color: string;
  label: string;
}

const pillBaseStyle = {
  display: "inline-flex",
  alignItems: "center",
  padding: "2px 10px",
  borderRadius: "9999px",
  fontSize: "12px",
  fontWeight: 600,
  whiteSpace: "nowrap" as const,
};

const confidenceStyles: Record<ConfidenceTier, BadgeStyle> = {
  high: { bg: "var(--success-soft)", color: "var(--success)", label: "High Confidence" },
  medium: { bg: "var(--accent-soft)", color: "var(--accent)", label: "Medium Confidence" },
  low: { bg: "var(--warning-soft)", color: "var(--warning)", label: "Low Confidence" },
  insufficient: { bg: "#f1f5f9", color: "var(--text-secondary)", label: "Insufficient Evidence" },
};

const eligibilityStyles: Record<EligibilityStatus, BadgeStyle> = {
  likely_eligible: { bg: "var(--success-soft)", color: "var(--success)", label: "Likely Eligible" },
  potential_concern: { bg: "var(--warning-soft)", color: "var(--warning)", label: "Potential Concern" },
  likely_ineligible: { bg: "var(--danger-soft)", color: "var(--danger)", label: "Likely Ineligible" },
  insufficient_information: {
    bg: "#f1f5f9",
    color: "var(--text-secondary)",
    label: "Eligibility Unknown",
  },
};

const actionStateStyles: Record<ActionState, BadgeStyle> = {
  active: { bg: "var(--accent-soft)", color: "var(--accent)", label: "Actionable" },
  saved: { bg: "var(--success-soft)", color: "var(--success)", label: "Saved" },
  already_handled: { bg: "#f1f5f9", color: "var(--text-secondary)", label: "Already Handled" },
  closed: { bg: "var(--danger-soft)", color: "var(--danger)", label: "Closed / Expired" },
  insufficient_evidence: {
    bg: "#f1f5f9",
    color: "var(--text-secondary)",
    label: "Insufficient Evidence",
  },
};

export function ConfidenceBadge({ tier }: { tier: ConfidenceTier }) {
  const s = confidenceStyles[tier];
  return (
    <span style={{ ...pillBaseStyle, backgroundColor: s.bg, color: s.color }}>
      {s.label}
    </span>
  );
}

export function EligibilityBadge({ status }: { status: EligibilityStatus }) {
  const s = eligibilityStyles[status];
  return (
    <span style={{ ...pillBaseStyle, backgroundColor: s.bg, color: s.color }}>
      {s.label}
    </span>
  );
}

export function ActionStateBadge({ state }: { state: ActionState }) {
  const s = actionStateStyles[state];
  return (
    <span style={{ ...pillBaseStyle, backgroundColor: s.bg, color: s.color }}>
      {s.label}
    </span>
  );
}
