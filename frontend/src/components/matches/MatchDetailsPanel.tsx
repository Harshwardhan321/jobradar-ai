import { ExternalLink, RefreshCw, X } from "lucide-react";
import { Application, ProfileJobMatchResult, SkillMatchItem } from "../../types";
import { JobTrackingControls } from "../applications/JobTrackingControls";
import {
  ActionStateBadge,
  ConfidenceBadge,
  EligibilityBadge,
} from "./MatchBadges";

interface MatchDetailsPanelProps {
  match: ProfileJobMatchResult;
  reevaluating: boolean;
  reevaluateError: string | null;
  onReevaluate: (jobId: number) => void;
  onClose: () => void;
  application?: Application | null;
  onApplicationChanged?: (updated: Application | null) => void | Promise<void>;
}

const DIMENSION_LABELS: { key: string; label: string }[] = [
  { key: "required_skills", label: "Required Skills" },
  { key: "role_alignment", label: "Role Alignment" },
  { key: "experience", label: "Experience" },
  { key: "preferred_skills", label: "Preferred Skills" },
  { key: "location", label: "Location / Work Arrangement" },
  { key: "seniority", label: "Seniority" },
  { key: "employment_type", label: "Employment Type" },
  { key: "education", label: "Education" },
  { key: "certifications", label: "Certifications" },
];

function formatLabel(value: string | null | undefined): string {
  if (!value) return "Unknown";
  return value.replace(/_/g, " ");
}

function renderSkillPills(
  items: SkillMatchItem[],
  style: { bg: string; color: string },
  emptyText: string
) {
  if (items.length === 0) {
    return (
      <span style={{ fontSize: "12px", color: "var(--text-muted)" }}>{emptyText}</span>
    );
  }
  return (
    <div style={{ display: "flex", flexWrap: "wrap", gap: "6px" }}>
      {items.map((item, idx) => (
        <span
          key={`${item.skill_id ?? "u"}-${item.name}-${idx}`}
          style={{
            fontSize: "12px",
            fontWeight: 500,
            padding: "2px 8px",
            borderRadius: "6px",
            backgroundColor: style.bg,
            color: style.color,
          }}
        >
          {item.name}
        </span>
      ))}
    </div>
  );
}

const sectionCardStyle = {
  backgroundColor: "var(--bg-surface)",
  border: "1px solid var(--border-color)",
  borderRadius: "var(--radius)",
  padding: "18px 20px",
  minWidth: 0,
  maxWidth: "100%",
  overflowWrap: "anywhere" as const,
};

const sectionTitleStyle = {
  fontSize: "14px",
  fontWeight: 700,
  marginBottom: "12px",
  color: "var(--text-primary)",
};

export function MatchDetailsPanel({
  match,
  reevaluating,
  reevaluateError,
  onReevaluate,
  onClose,
  application = null,
  onApplicationChanged,
}: MatchDetailsPanelProps) {
  const sb = match.score_breakdown;
  const rf = match.ranking_factors;
  const ea = match.eligibility_assessment;
  const sa = match.skill_analysis;
  const company = match.job_summary?.company || "Company unspecified";

  const mentionedAll: SkillMatchItem[] = [
    ...sa.matched_mentioned_skills,
    ...sa.unmatched_mentioned_skills,
  ];

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "16px", minWidth: 0, maxWidth: "100%" }}>
      {/* Header */}
      <div style={sectionCardStyle}>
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
            <div
              style={{
                display: "flex",
                alignItems: "center",
                gap: "8px",
                flexWrap: "wrap",
                marginBottom: "8px",
              }}
            >
              <span
                style={{
                  fontSize: "12px",
                  fontWeight: 700,
                  color:
                    match.priority_rank !== null
                      ? "var(--accent)"
                      : "var(--text-secondary)",
                  backgroundColor:
                    match.priority_rank !== null ? "var(--accent-soft)" : "#f1f5f9",
                  padding: "2px 8px",
                  borderRadius: "6px",
                }}
              >
                {match.priority_rank !== null
                  ? `#${match.priority_rank} Priority`
                  : "Not Ranked"}
              </span>
              {rf && <ActionStateBadge state={rf.action_state} />}
              {ea && <EligibilityBadge status={ea.status} />}
              {sb && <ConfidenceBadge tier={sb.confidence_tier} />}
            </div>

            <h2 style={{ fontSize: "20px", fontWeight: 700, marginBottom: "4px" }}>
              {match.role_analysis.job_title}
            </h2>
            <div style={{ fontSize: "14px", color: "var(--text-secondary)" }}>
              <strong>{company}</strong>
              {match.location_analysis.job_location
                ? ` · ${match.location_analysis.job_location}`
                : ""}
              {match.location_analysis.job_remote_type !== "unknown"
                ? ` · ${formatLabel(match.location_analysis.job_remote_type)}`
                : ""}
              {match.employment_analysis.job_employment_type !== "unknown"
                ? ` · ${formatLabel(match.employment_analysis.job_employment_type)}`
                : ""}
            </div>
          </div>

          <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
            {match.job_summary?.url && (
              <a
                href={match.job_summary.url}
                target="_blank"
                rel="noopener noreferrer"
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  gap: "6px",
                  padding: "7px 12px",
                  borderRadius: "6px",
                  border: "1px solid var(--border-color)",
                  fontSize: "12px",
                  fontWeight: 600,
                  color: "var(--text-primary)",
                  textDecoration: "none",
                }}
              >
                Open Listing <ExternalLink size={13} />
              </a>
            )}
            <button
              type="button"
              disabled={reevaluating}
              onClick={() => onReevaluate(match.job_id)}
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: "6px",
                padding: "7px 12px",
                borderRadius: "6px",
                border: "none",
                backgroundColor: "var(--accent)",
                color: "#ffffff",
                fontSize: "12px",
                fontWeight: 600,
                opacity: reevaluating ? 0.7 : 1,
              }}
            >
              <RefreshCw size={13} />
              {reevaluating ? "Re-evaluating..." : "Re-evaluate Match"}
            </button>
            <button
              type="button"
              onClick={onClose}
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: "4px",
                padding: "7px 12px",
                borderRadius: "6px",
                border: "1px solid var(--border-color)",
                backgroundColor: "var(--bg-surface)",
                fontSize: "12px",
                fontWeight: 600,
              }}
            >
              <X size={13} />
              Close
            </button>
          </div>
        </div>

        {/* Inline Application Tracking Controls */}
        <div
          style={{
            marginTop: "12px",
            paddingTop: "12px",
            borderTop: "1px solid var(--border-color)",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: "12px",
            flexWrap: "wrap",
          }}
        >
          <span style={{ fontSize: "12px", fontWeight: 600, color: "var(--text-secondary)" }}>
            Application Tracking:
          </span>
          <JobTrackingControls
            profileId={match.profile_id}
            jobId={match.job_id}
            application={application}
            onChanged={onApplicationChanged}
          />
        </div>

        {/* Stale warning */}
        {!match.is_current && (
          <div
            style={{
              marginTop: "12px",
              padding: "10px 12px",
              borderRadius: "8px",
              backgroundColor: "var(--warning-soft)",
              color: "var(--warning)",
              fontSize: "12px",
              fontWeight: 500,
            }}
          >
            This match evaluation is stale or uses an older scoring version (
            {match.matching_version}). Re-evaluate to refresh compatibility and priority.
          </div>
        )}

        {reevaluateError && (
          <div
            style={{
              marginTop: "12px",
              padding: "10px 12px",
              borderRadius: "8px",
              backgroundColor: "var(--danger-soft)",
              color: "var(--danger)",
              fontSize: "12px",
            }}
          >
            {reevaluateError}
          </div>
        )}

        {/* Top Score Strip */}
        <div
          style={{
            marginTop: "16px",
            paddingTop: "14px",
            borderTop: "1px solid var(--border-color)",
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))",
            gap: "12px",
          }}
        >
          <div>
            <div style={{ fontSize: "11px", color: "var(--text-muted)", fontWeight: 600 }}>
              Profile Compatibility
            </div>
            <div style={{ fontSize: "22px", fontWeight: 700 }}>
              {match.match_score !== null
                ? `${Math.round(match.match_score)}%`
                : "Insufficient Data"}
            </div>
          </div>
          <div>
            <div style={{ fontSize: "11px", color: "var(--text-muted)", fontWeight: 600 }}>
              Application Priority
            </div>
            <div style={{ fontSize: "22px", fontWeight: 700, color: "var(--accent)" }}>
              {match.priority_score !== null ? match.priority_score.toFixed(1) : "Not Ranked"}
            </div>
          </div>
          <div>
            <div style={{ fontSize: "11px", color: "var(--text-muted)", fontWeight: 600 }}>
              Evidence Completeness
            </div>
            <div style={{ fontSize: "16px", fontWeight: 600 }}>
              {sb ? `${Math.round(sb.evidence_completeness * 100)}%` : "Unavailable"}
            </div>
          </div>
          <div>
            <div style={{ fontSize: "11px", color: "var(--text-muted)", fontWeight: 600 }}>
              Skill Resolution Rate
            </div>
            <div style={{ fontSize: "16px", fontWeight: 600 }}>
              {sb && sb.skill_resolution_rate !== null
                ? `${Math.round(sb.skill_resolution_rate * 100)}%`
                : "Unknown"}
            </div>
          </div>
        </div>

        <p style={{ fontSize: "11px", color: "var(--text-muted)", marginTop: "10px" }}>
          Compatibility scores are evidence-based comparisons, not hiring probabilities or
          guarantees.
        </p>
      </div>

      {/* Score Breakdown */}
      <div style={sectionCardStyle}>
        <h3 style={sectionTitleStyle}>Score Breakdown by Dimension</h3>
        {!sb ? (
          <p style={{ fontSize: "13px", color: "var(--text-secondary)" }}>
            Score breakdown is unavailable for this evaluation.
          </p>
        ) : (
          <div style={{ overflowX: "auto", maxWidth: "100%" }}>
            <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "13px" }}>
              <thead>
                <tr
                  style={{
                    borderBottom: "1px solid var(--border-color)",
                    textAlign: "left",
                    color: "var(--text-secondary)",
                    fontSize: "12px",
                  }}
                >
                  <th style={{ padding: "8px 6px" }}>Dimension</th>
                  <th style={{ padding: "8px 6px" }}>Component Score</th>
                  <th style={{ padding: "8px 6px" }}>Base Weight</th>
                  <th style={{ padding: "8px 6px" }}>Normalized Weight</th>
                </tr>
              </thead>
              <tbody>
                {DIMENSION_LABELS.map(({ key, label }) => {
                  const score = sb.component_scores[key];
                  const baseW = sb.base_weights[key];
                  const normW = sb.normalized_weights[key];
                  return (
                    <tr key={key} style={{ borderBottom: "1px solid var(--border-color)" }}>
                      <td style={{ padding: "8px 6px", fontWeight: 500 }}>{label}</td>
                      <td
                        style={{
                          padding: "8px 6px",
                          color: score === null || score === undefined ? "var(--text-muted)" : "var(--text-primary)",
                          fontWeight: 600,
                        }}
                      >
                        {score !== null && score !== undefined
                          ? `${Math.round(score * 100)}%`
                          : "Unknown"}
                      </td>
                      <td style={{ padding: "8px 6px", color: "var(--text-secondary)" }}>
                        {baseW !== undefined ? `${baseW}%` : "—"}
                      </td>
                      <td style={{ padding: "8px 6px", color: "var(--text-secondary)" }}>
                        {normW !== undefined ? `${normW.toFixed(1)}%` : "Excluded"}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Skill Analysis */}
      <div style={sectionCardStyle}>
        <h3 style={sectionTitleStyle}>Skill Analysis</h3>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: "14px" }}>
          <div>
            <div style={{ fontSize: "12px", fontWeight: 600, marginBottom: "6px" }}>
              Required Skills Matched ({sa.matched_required_skills.length})
            </div>
            {renderSkillPills(
              sa.matched_required_skills,
              { bg: "var(--success-soft)", color: "var(--success)" },
              "None matched"
            )}
          </div>
          <div>
            <div style={{ fontSize: "12px", fontWeight: 600, marginBottom: "6px" }}>
              Required Skills Missing ({sa.missing_required_skills.length})
            </div>
            {renderSkillPills(
              sa.missing_required_skills,
              { bg: "var(--danger-soft)", color: "var(--danger)" },
              "None missing"
            )}
          </div>
          <div>
            <div style={{ fontSize: "12px", fontWeight: 600, marginBottom: "6px" }}>
              Preferred Skills Matched ({sa.matched_preferred_skills.length})
            </div>
            {renderSkillPills(
              sa.matched_preferred_skills,
              { bg: "var(--accent-soft)", color: "var(--accent)" },
              "None matched"
            )}
          </div>
          <div>
            <div style={{ fontSize: "12px", fontWeight: 600, marginBottom: "6px" }}>
              Preferred Skills Missing ({sa.missing_preferred_skills.length})
            </div>
            {renderSkillPills(
              sa.missing_preferred_skills,
              { bg: "#f1f5f9", color: "var(--text-secondary)" },
              "None missing"
            )}
          </div>
          <div>
            <div style={{ fontSize: "12px", fontWeight: 600, marginBottom: "6px" }}>
              Mentioned Skills ({mentionedAll.length})
            </div>
            {renderSkillPills(
              mentionedAll,
              { bg: "#f1f5f9", color: "var(--text-secondary)" },
              "None mentioned"
            )}
          </div>
          <div>
            <div style={{ fontSize: "12px", fontWeight: 600, marginBottom: "6px" }}>
              Unresolved Job Skills ({sa.unresolved_job_skills.length})
            </div>
            {sa.unresolved_job_skills.length === 0 ? (
              <span style={{ fontSize: "12px", color: "var(--text-muted)" }}>None</span>
            ) : (
              <div style={{ display: "flex", flexWrap: "wrap", gap: "6px" }}>
                {sa.unresolved_job_skills.map((raw) => (
                  <span
                    key={raw}
                    style={{
                      fontSize: "12px",
                      padding: "2px 8px",
                      borderRadius: "6px",
                      backgroundColor: "var(--warning-soft)",
                      color: "var(--warning)",
                    }}
                  >
                    {raw}
                  </span>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Other Matching Dimensions */}
      <div style={sectionCardStyle}>
        <h3 style={sectionTitleStyle}>Dimension Evidence</h3>
        <div style={{ display: "flex", flexDirection: "column", gap: "10px", fontSize: "13px" }}>
          <div>
            <strong>Role:</strong> {formatLabel(match.role_analysis.status)} —{" "}
            {match.role_analysis.evidence.join(" ") || "No role evidence."}
          </div>
          <div>
            <strong>Experience:</strong> {formatLabel(match.experience_analysis.status)} —{" "}
            {match.experience_analysis.explanation}
          </div>
          <div>
            <strong>Seniority:</strong> {formatLabel(match.seniority_analysis.status)} —{" "}
            {match.seniority_analysis.explanation}
          </div>
          <div>
            <strong>Location:</strong> {formatLabel(match.location_analysis.status)} —{" "}
            {match.location_analysis.explanation}
          </div>
          <div>
            <strong>Employment Type:</strong> {formatLabel(match.employment_analysis.status)} —{" "}
            {match.employment_analysis.explanation}
          </div>
          <div>
            <strong>Education:</strong> {formatLabel(match.education_analysis.status)} —{" "}
            {match.education_analysis.explanation}
          </div>
          <div>
            <strong>Certifications:</strong> {match.certification_analysis.explanation}
          </div>
        </div>
      </div>

      {/* Explainability Factors & Data Quality */}
      <div style={sectionCardStyle}>
        <h3 style={sectionTitleStyle}>Explainability & Data Quality</h3>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))", gap: "14px", fontSize: "13px" }}>
          <div>
            <div style={{ fontSize: "12px", fontWeight: 700, color: "var(--success)", marginBottom: "6px" }}>
              Positive Factors
            </div>
            {match.positive_factors.length === 0 ? (
              <span style={{ color: "var(--text-muted)" }}>None recorded</span>
            ) : (
              <ul style={{ paddingLeft: "18px", display: "flex", flexDirection: "column", gap: "4px" }}>
                {match.positive_factors.map((f, i) => (
                  <li key={i}>{f}</li>
                ))}
              </ul>
            )}
          </div>
          <div>
            <div style={{ fontSize: "12px", fontWeight: 700, color: "var(--danger)", marginBottom: "6px" }}>
              Negative Factors
            </div>
            {match.negative_factors.length === 0 ? (
              <span style={{ color: "var(--text-muted)" }}>None recorded</span>
            ) : (
              <ul style={{ paddingLeft: "18px", display: "flex", flexDirection: "column", gap: "4px" }}>
                {match.negative_factors.map((f, i) => (
                  <li key={i}>{f}</li>
                ))}
              </ul>
            )}
          </div>
          <div>
            <div style={{ fontSize: "12px", fontWeight: 700, color: "var(--text-secondary)", marginBottom: "6px" }}>
              Unknown Factors
            </div>
            {match.unknown_factors.length === 0 ? (
              <span style={{ color: "var(--text-muted)" }}>None</span>
            ) : (
              <ul style={{ paddingLeft: "18px", display: "flex", flexDirection: "column", gap: "4px" }}>
                {match.unknown_factors.map((f, i) => (
                  <li key={i}>{f}</li>
                ))}
              </ul>
            )}
          </div>
        </div>

        {(match.data_quality.notes.length > 0 ||
          match.data_quality.missing_profile_inputs.length > 0 ||
          match.data_quality.missing_job_inputs.length > 0) && (
          <div
            style={{
              marginTop: "12px",
              paddingTop: "10px",
              borderTop: "1px solid var(--border-color)",
              fontSize: "12px",
              color: "var(--text-secondary)",
            }}
          >
            {match.data_quality.missing_profile_inputs.length > 0 && (
              <div>
                Missing profile inputs: {match.data_quality.missing_profile_inputs.join(", ")}
              </div>
            )}
            {match.data_quality.missing_job_inputs.length > 0 && (
              <div>
                Missing job inputs: {match.data_quality.missing_job_inputs.join(", ")}
              </div>
            )}
            {match.data_quality.notes.map((n, i) => (
              <div key={i}>{n}</div>
            ))}
          </div>
        )}
      </div>

      {/* Eligibility Assessment */}
      <div style={sectionCardStyle}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px", marginBottom: "10px" }}>
          <h3 style={{ ...sectionTitleStyle, marginBottom: 0 }}>Eligibility Assessment</h3>
          {ea && <EligibilityBadge status={ea.status} />}
        </div>
        <p style={{ fontSize: "12px", color: "var(--text-muted)", marginBottom: "10px" }}>
          Note: A potential concern highlights an apparent gap or preference mismatch and is not
          equivalent to confirmed ineligibility.
        </p>
        {!ea ? (
          <span style={{ fontSize: "13px", color: "var(--text-secondary)" }}>
            Eligibility assessment unavailable.
          </span>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: "8px", fontSize: "13px" }}>
            {ea.checks.map((c) => (
              <div
                key={c.constraint}
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  gap: "12px",
                  padding: "6px 0",
                  borderBottom: "1px solid var(--border-color)",
                  flexWrap: "wrap",
                }}
              >
                <div>
                  <strong>{formatLabel(c.constraint)}:</strong> {c.reason}
                </div>
                <span style={{ fontSize: "12px", fontWeight: 600, color: "var(--text-secondary)" }}>
                  {formatLabel(c.state)}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Priority Explanation */}
      <div style={sectionCardStyle}>
        <h3 style={sectionTitleStyle}>Priority Calculation Explanation</h3>
        {!rf ? (
          <p style={{ fontSize: "13px", color: "var(--text-secondary)" }}>
            Priority calculation details are unavailable for this evaluation.
          </p>
        ) : (
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: "10px", fontSize: "13px" }}>
            <div>
              <div style={{ fontSize: "11px", color: "var(--text-muted)" }}>Action State</div>
              <div style={{ fontWeight: 600 }}>{formatLabel(rf.action_state)}</div>
            </div>
            <div>
              <div style={{ fontSize: "11px", color: "var(--text-muted)" }}>Lifecycle Gate</div>
              <div style={{ fontWeight: 600 }}>{rf.gate_reason || "None (Active)"}</div>
            </div>
            <div>
              <div style={{ fontSize: "11px", color: "var(--text-muted)" }}>Freshness Status</div>
              <div style={{ fontWeight: 600 }}>
                {rf.freshness_status === "known" && rf.freshness_score !== null
                  ? `${rf.freshness_score.toFixed(2)} (${rf.posted_age_days ?? 0}d old)`
                  : "Unknown"}
              </div>
            </div>
            <div>
              <div style={{ fontSize: "11px", color: "var(--text-muted)" }}>Effective Freshness</div>
              <div style={{ fontWeight: 600 }}>
                {rf.effective_freshness !== null ? rf.effective_freshness.toFixed(2) : "—"}
              </div>
            </div>
            <div>
              <div style={{ fontSize: "11px", color: "var(--text-muted)" }}>Base Priority</div>
              <div style={{ fontWeight: 600 }}>
                {rf.base_priority !== null ? rf.base_priority.toFixed(2) : "—"}
              </div>
            </div>
            <div>
              <div style={{ fontSize: "11px", color: "var(--text-muted)" }}>Eligibility Multiplier</div>
              <div style={{ fontWeight: 600 }}>
                {rf.eligibility_multiplier !== null ? `${rf.eligibility_multiplier.toFixed(2)}x` : "—"}
              </div>
            </div>
            <div>
              <div style={{ fontSize: "11px", color: "var(--text-muted)" }}>Saved Bonus</div>
              <div style={{ fontWeight: 600 }}>+{rf.saved_bonus.toFixed(1)}</div>
            </div>
            <div>
              <div style={{ fontSize: "11px", color: "var(--text-muted)" }}>Final Priority Score</div>
              <div style={{ fontWeight: 700, color: "var(--accent)" }}>
                {rf.priority_score !== null ? rf.priority_score.toFixed(2) : "Not Ranked"}
              </div>
            </div>
            <div>
              <div style={{ fontSize: "11px", color: "var(--text-muted)" }}>Ranked At</div>
              <div style={{ fontWeight: 500 }}>{new Date(rf.ranked_at).toLocaleString()}</div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
