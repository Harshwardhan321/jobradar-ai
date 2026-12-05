import { ApplicationStatus } from "../../types";

const statusStyles: Record<
  ApplicationStatus,
  { bg: string; color: string; label: string }
> = {
  saved: { bg: "#f1f5f9", color: "#475569", label: "Saved" },
  applied: { bg: "#eff6ff", color: "#2563eb", label: "Applied" },
  interviewing: { bg: "#fffbeb", color: "#d97706", label: "Interviewing" },
  offer: { bg: "#f0fdf4", color: "#16a34a", label: "Offer" },
  rejected: { bg: "#fef2f2", color: "#dc2626", label: "Rejected" },
  withdrawn: { bg: "#f1f5f9", color: "#64748b", label: "Withdrawn" },
  archived: { bg: "#f8fafc", color: "#64748b", label: "Archived" },
};

export function StatusBadge({ status }: { status: ApplicationStatus }) {
  const style = statusStyles[status];
  return (
    <span
      style={{
        display: "inline-block",
        padding: "2px 10px",
        borderRadius: "9999px",
        fontSize: "12px",
        fontWeight: 600,
        backgroundColor: style.bg,
        color: style.color,
      }}
    >
      {style.label}
    </span>
  );
}
