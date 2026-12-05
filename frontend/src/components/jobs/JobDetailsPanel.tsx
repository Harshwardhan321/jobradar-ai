import { useEffect, useState } from "react";
import { ExternalLink, Sparkles } from "lucide-react";
import {
  evaluateProfileJobMatch,
  fetchActiveProfile,
  fetchProfileJobMatch,
} from "../../api/client";
import { Application, Job, ProfileJobMatchResult } from "../../types";
import { JobTrackingControls } from "../applications/JobTrackingControls";
import { MatchDetailsPanel } from "../matches/MatchDetailsPanel";

interface JobDetailsPanelProps {
  job: Job;
  onClose: () => void;
  onEdit: (job: Job) => void;
  onRequestDelete: (job: Job) => void;
  profileId?: number | null;
  application?: Application | null;
  onApplicationChanged?: (updated: Application | null) => void | Promise<void>;
}

function formatDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

function formatSalary(job: Job): string {
  const cur = job.currency || "USD";
  if (job.salary_min != null && job.salary_max != null) {
    return `${cur} ${job.salary_min.toLocaleString()} – ${job.salary_max.toLocaleString()}`;
  }
  if (job.salary_min != null) {
    return `${cur} ${job.salary_min.toLocaleString()}+`;
  }
  if (job.salary_max != null) {
    return `Up to ${cur} ${job.salary_max.toLocaleString()}`;
  }
  return "Not specified";
}

export function JobDetailsPanel({
  job,
  onClose,
  onEdit,
  onRequestDelete,
  profileId = null,
  application = null,
  onApplicationChanged,
}: JobDetailsPanelProps) {
  const [evaluating, setEvaluating] = useState(false);
  const [matchError, setMatchError] = useState<string | null>(null);
  const [evaluatedMatch, setEvaluatedMatch] = useState<ProfileJobMatchResult | null>(null);
  const [showMatchDetails, setShowMatchDetails] = useState(false);

  useEffect(() => {
    setEvaluatedMatch(null);
    setShowMatchDetails(false);
    setMatchError(null);
  }, [job.id, profileId]);

  const handleTrackingChanged = async (updated: Application | null) => {
    if (onApplicationChanged) {
      await onApplicationChanged(updated);
    }
    if (profileId && evaluatedMatch) {
      try {
        const fresh = await fetchProfileJobMatch(profileId, job.id);
        setEvaluatedMatch(fresh);
      } catch {
        // Ignore if match was not persisted
      }
    }
  };

  const handleEvaluateForActiveProfile = async () => {
    if (evaluating) return;
    setEvaluating(true);
    setMatchError(null);
    try {
      let targetProfileId = profileId;
      if (targetProfileId === null) {
        const activeProfile = await fetchActiveProfile();
        if (!activeProfile) {
          setMatchError(
            "No active career profile found. Activate or create a profile in My Profile first."
          );
          return;
        }
        targetProfileId = activeProfile.id;
      }
      const res = await evaluateProfileJobMatch(targetProfileId, job.id);
      setEvaluatedMatch(res);
    } catch (err) {
      setMatchError(
        err instanceof Error ? err.message : "Failed to evaluate match for active profile."
      );
    } finally {
      setEvaluating(false);
    }
  };

  if (showMatchDetails && evaluatedMatch) {
    return (
      <MatchDetailsPanel
        match={evaluatedMatch}
        reevaluating={evaluating}
        reevaluateError={matchError}
        onReevaluate={() => void handleEvaluateForActiveProfile()}
        onClose={() => setShowMatchDetails(false)}
        application={application}
        onApplicationChanged={handleTrackingChanged}
      />
    );
  }

  return (
    <div
      style={{
        backgroundColor: "var(--bg-surface)",
        border: "1px solid var(--border-color)",
        borderRadius: "var(--radius)",
        padding: "24px",
        display: "flex",
        flexDirection: "column",
        gap: "18px",
      }}
    >
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "flex-start",
          gap: "12px",
          flexWrap: "wrap",
        }}
      >
        <div>
          <div style={{ fontSize: "12px", color: "var(--accent)", fontWeight: 600 }}>
            {job.source_name || "manual"} · {job.status.toUpperCase()}
          </div>
          <h2 style={{ fontSize: "20px", fontWeight: 700, marginTop: "2px" }}>
            {job.title}
          </h2>
          <div style={{ fontSize: "14px", color: "var(--text-secondary)" }}>
            {job.company}
            {job.location ? ` · ${job.location}` : ""}
          </div>
        </div>

        <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
          <button
            type="button"
            disabled={evaluating}
            onClick={() => void handleEvaluateForActiveProfile()}
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: "6px",
              padding: "6px 12px",
              borderRadius: "6px",
              border: "none",
              backgroundColor: "var(--accent-soft)",
              color: "var(--accent)",
              fontSize: "12px",
              fontWeight: 600,
              opacity: evaluating ? 0.7 : 1,
            }}
          >
            <Sparkles size={13} />
            {evaluating ? "Evaluating..." : "Evaluate Match for Active Profile"}
          </button>
          {job.url && (
            <a
              href={job.url}
              target="_blank"
              rel="noopener noreferrer"
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: "6px",
                padding: "6px 12px",
                borderRadius: "6px",
                backgroundColor: "var(--accent)",
                color: "#ffffff",
                fontSize: "12px",
                fontWeight: 600,
                textDecoration: "none",
              }}
            >
              Open Listing <ExternalLink size={14} />
            </a>
          )}
          <button
            type="button"
            onClick={() => onEdit(job)}
            style={{
              padding: "6px 12px",
              borderRadius: "6px",
              border: "1px solid var(--border-color)",
              backgroundColor: "var(--bg-surface)",
              fontSize: "12px",
              fontWeight: 600,
            }}
          >
            Edit
          </button>
          <button
            type="button"
            onClick={() => onRequestDelete(job)}
            style={{
              padding: "6px 12px",
              borderRadius: "6px",
              border: "1px solid var(--border-color)",
              backgroundColor: "transparent",
              color: "var(--danger)",
              fontSize: "12px",
              fontWeight: 500,
            }}
          >
            Delete / Archive
          </button>
          <button
            type="button"
            onClick={onClose}
            style={{
              padding: "6px 12px",
              borderRadius: "6px",
              border: "1px solid var(--border-color)",
              backgroundColor: "#f8fafc",
              fontSize: "12px",
              fontWeight: 500,
            }}
          >
            Back to List
          </button>
        </div>
      </div>

      {profileId !== null && (
        <div
          style={{
            padding: "12px 16px",
            borderRadius: "8px",
            backgroundColor: "#f8fafc",
            border: "1px solid var(--border-color)",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: "12px",
            flexWrap: "wrap",
          }}
        >
          <span style={{ fontSize: "12px", fontWeight: 600, color: "var(--text-secondary)" }}>
            Application Tracking (Selected Profile):
          </span>
          <JobTrackingControls
            profileId={profileId}
            jobId={job.id}
            application={application}
            onChanged={handleTrackingChanged}
          />
        </div>
      )}

      {matchError && (
        <div
          style={{
            padding: "10px 14px",
            borderRadius: "8px",
            backgroundColor: "var(--danger-soft)",
            color: "var(--danger)",
            fontSize: "13px",
          }}
        >
          {matchError}
        </div>
      )}

      {evaluatedMatch && (
        <div
          style={{
            padding: "14px 16px",
            borderRadius: "8px",
            backgroundColor: "var(--accent-soft)",
            border: "1px solid var(--border-color)",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: "12px",
            flexWrap: "wrap",
          }}
        >
          <div style={{ fontSize: "13px" }}>
            <strong>Active Profile Match:</strong>{" "}
            {evaluatedMatch.match_score !== null
              ? `${Math.round(evaluatedMatch.match_score)}% Compatibility`
              : "Insufficient Data"}
            {" · "}
            {evaluatedMatch.priority_score !== null
              ? `${evaluatedMatch.priority_score.toFixed(1)} Priority`
              : "Not Ranked"}
            {evaluatedMatch.eligibility_assessment
              ? ` · ${evaluatedMatch.eligibility_assessment.status.replace(/_/g, " ")}`
              : ""}
          </div>
          <button
            type="button"
            onClick={() => setShowMatchDetails(true)}
            style={{
              padding: "6px 12px",
              borderRadius: "6px",
              border: "none",
              backgroundColor: "var(--accent)",
              color: "#ffffff",
              fontSize: "12px",
              fontWeight: 600,
            }}
          >
            Open Match Details
          </button>
        </div>
      )}

      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))",
          gap: "14px",
          padding: "16px",
          backgroundColor: "#f8fafc",
          borderRadius: "8px",
        }}
      >
        <div>
          <div style={{ fontSize: "11px", color: "var(--text-muted)" }}>Work Arrangement</div>
          <div style={{ fontSize: "13px", fontWeight: 600, textTransform: "capitalize" }}>
            {job.remote_type}
          </div>
        </div>
        <div>
          <div style={{ fontSize: "11px", color: "var(--text-muted)" }}>Employment Type</div>
          <div style={{ fontSize: "13px", fontWeight: 600, textTransform: "capitalize" }}>
            {job.employment_type}
          </div>
        </div>
        <div>
          <div style={{ fontSize: "11px", color: "var(--text-muted)" }}>Salary</div>
          <div style={{ fontSize: "13px", fontWeight: 600 }}>{formatSalary(job)}</div>
        </div>
        <div>
          <div style={{ fontSize: "11px", color: "var(--text-muted)" }}>Experience</div>
          <div style={{ fontSize: "13px", fontWeight: 600 }}>
            {job.experience_requirement || "Not specified"}
          </div>
        </div>
        <div>
          <div style={{ fontSize: "11px", color: "var(--text-muted)" }}>Posted Date</div>
          <div style={{ fontSize: "13px", fontWeight: 600 }}>{formatDate(job.posted_at)}</div>
        </div>
        <div>
          <div style={{ fontSize: "11px", color: "var(--text-muted)" }}>Expiry Date</div>
          <div style={{ fontSize: "13px", fontWeight: 600 }}>{formatDate(job.expires_at)}</div>
        </div>
        <div>
          <div style={{ fontSize: "11px", color: "var(--text-muted)" }}>Date Added</div>
          <div style={{ fontSize: "13px", fontWeight: 600 }}>{formatDate(job.ingested_at)}</div>
        </div>
        <div>
          <div style={{ fontSize: "11px", color: "var(--text-muted)" }}>Last Updated</div>
          <div style={{ fontSize: "13px", fontWeight: 600 }}>{formatDate(job.updated_at)}</div>
        </div>
      </div>

      <div>
        <h3 style={{ fontSize: "14px", fontWeight: 600, marginBottom: "8px" }}>
          Job Description
        </h3>
        <div
          style={{
            padding: "16px",
            borderRadius: "8px",
            backgroundColor: "#f8fafc",
            border: "1px solid var(--border-color)",
            fontSize: "14px",
            lineHeight: 1.6,
            color: "var(--text-primary)",
            whiteSpace: "pre-wrap",
          }}
        >
          {job.description || "No description provided."}
        </div>
      </div>
    </div>
  );
}
