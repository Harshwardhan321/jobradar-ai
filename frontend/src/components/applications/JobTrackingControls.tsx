import { useEffect, useRef, useState } from "react";
import {
  createApplication,
  deleteApplication,
  updateApplication,
} from "../../api/client";
import { Application, ApplicationStatus } from "../../types";
import { StatusBadge } from "../common/StatusBadge";

const ALL_STATUSES: { value: ApplicationStatus; label: string }[] = [
  { value: "saved", label: "Saved" },
  { value: "applied", label: "Applied" },
  { value: "interviewing", label: "Interviewing" },
  { value: "offer", label: "Offer" },
  { value: "rejected", label: "Rejected" },
  { value: "withdrawn", label: "Withdrawn" },
  { value: "archived", label: "Archived" },
];

interface JobTrackingControlsProps {
  profileId: number;
  jobId: number;
  application: Application | null;
  onChanged?: (updated: Application | null) => void | Promise<void>;
  compact?: boolean;
}

export function JobTrackingControls({
  profileId,
  jobId,
  application,
  onChanged,
  compact = false,
}: JobTrackingControlsProps) {
  const [busy, setBusy] = useState(false);
  const [confirmRemove, setConfirmRemove] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const latestProfileRef = useRef(profileId);
  latestProfileRef.current = profileId;

  useEffect(() => {
    setConfirmRemove(false);
    setError(null);
  }, [profileId, jobId, application?.id]);

  const handleCreate = async (status: ApplicationStatus) => {
    if (busy) return;
    const reqProfileId = profileId;
    setBusy(true);
    setError(null);
    try {
      const created = await createApplication(reqProfileId, {
        job_id: jobId,
        status,
      });
      if (latestProfileRef.current !== reqProfileId) return;
      if (onChanged) await onChanged(created);
    } catch (err) {
      if (latestProfileRef.current !== reqProfileId) return;
      setError(err instanceof Error ? err.message : "Failed to save application.");
    } finally {
      if (latestProfileRef.current === reqProfileId) {
        setBusy(false);
      }
    }
  };

  const handleStatusChange = async (nextStatus: ApplicationStatus) => {
    if (!application || busy || nextStatus === application.status) return;
    const reqProfileId = profileId;
    setBusy(true);
    setError(null);
    try {
      const updated = await updateApplication(reqProfileId, application.id, {
        status: nextStatus,
      });
      if (latestProfileRef.current !== reqProfileId) return;
      if (onChanged) await onChanged(updated);
    } catch (err) {
      if (latestProfileRef.current !== reqProfileId) return;
      setError(err instanceof Error ? err.message : "Failed to update status.");
    } finally {
      if (latestProfileRef.current === reqProfileId) {
        setBusy(false);
      }
    }
  };

  const handleRemove = async () => {
    if (!application || busy) return;
    const reqProfileId = profileId;
    setBusy(true);
    setError(null);
    try {
      await deleteApplication(reqProfileId, application.id);
      if (latestProfileRef.current !== reqProfileId) return;
      setConfirmRemove(false);
      if (onChanged) await onChanged(null);
    } catch (err) {
      if (latestProfileRef.current !== reqProfileId) return;
      setError(err instanceof Error ? err.message : "Failed to remove tracking.");
    } finally {
      if (latestProfileRef.current === reqProfileId) {
        setBusy(false);
      }
    }
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "6px", alignItems: compact ? "flex-end" : "flex-start" }}>
      <div style={{ display: "flex", alignItems: "center", gap: "6px", flexWrap: "wrap" }}>
        {!application ? (
          <>
            <button
              type="button"
              disabled={busy}
              onClick={() => void handleCreate("saved")}
              style={{
                padding: "5px 10px",
                borderRadius: "6px",
                border: "1px solid var(--border-color)",
                backgroundColor: "var(--bg-surface)",
                color: "var(--text-primary)",
                fontSize: "12px",
                fontWeight: 600,
                opacity: busy ? 0.6 : 1,
              }}
            >
              {busy ? "Saving..." : "Save Job"}
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => void handleCreate("applied")}
              style={{
                padding: "5px 10px",
                borderRadius: "6px",
                border: "none",
                backgroundColor: "var(--accent)",
                color: "#ffffff",
                fontSize: "12px",
                fontWeight: 600,
                opacity: busy ? 0.6 : 1,
              }}
            >
              Mark Applied
            </button>
          </>
        ) : (
          <>
            <StatusBadge status={application.status} />
            <select
              aria-label={`Application status for job ${jobId}`}
              value={application.status}
              disabled={busy}
              onChange={(e) => void handleStatusChange(e.target.value as ApplicationStatus)}
              style={{
                padding: "4px 8px",
                borderRadius: "6px",
                border: "1px solid var(--border-color)",
                backgroundColor: "var(--bg-surface)",
                fontSize: "12px",
                fontWeight: 600,
              }}
            >
              {ALL_STATUSES.map((st) => (
                <option key={st.value} value={st.value}>
                  {st.label}
                </option>
              ))}
            </select>

            {!confirmRemove ? (
              <button
                type="button"
                disabled={busy}
                onClick={() => setConfirmRemove(true)}
                style={{
                  padding: "4px 8px",
                  borderRadius: "6px",
                  border: "1px solid var(--border-color)",
                  backgroundColor: "transparent",
                  color: "var(--danger)",
                  fontSize: "11px",
                  fontWeight: 600,
                }}
              >
                Remove
              </button>
            ) : (
              <>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void handleRemove()}
                  style={{
                    padding: "4px 8px",
                    borderRadius: "6px",
                    border: "none",
                    backgroundColor: "var(--danger)",
                    color: "#ffffff",
                    fontSize: "11px",
                    fontWeight: 600,
                  }}
                >
                  {busy ? "Removing..." : "Confirm"}
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => setConfirmRemove(false)}
                  style={{
                    padding: "4px 8px",
                    borderRadius: "6px",
                    border: "1px solid var(--border-color)",
                    backgroundColor: "var(--bg-surface)",
                    fontSize: "11px",
                  }}
                >
                  Cancel
                </button>
              </>
            )}
          </>
        )}
      </div>

      {error && (
        <span style={{ fontSize: "11px", color: "var(--danger)" }}>{error}</span>
      )}
    </div>
  );
}
