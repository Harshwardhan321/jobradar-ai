import { useCallback, useEffect, useState } from "react";
import { fetchProfileReadiness } from "../../api/client";
import { ProfileReadiness } from "../../types";

interface ProfileReadinessSectionProps {
  profileId: number;
  refreshKey: number;
}

function getScoreColor(score: number): string {
  if (score >= 90) return "var(--success)";
  if (score >= 70) return "var(--accent)";
  if (score >= 40) return "var(--warning)";
  return "var(--danger)";
}

export function ProfileReadinessSection({
  profileId,
  refreshKey,
}: ProfileReadinessSectionProps) {
  const [readiness, setReadiness] = useState<ProfileReadiness | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadReadiness = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchProfileReadiness(profileId);
      setReadiness(data);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to evaluate profile readiness"
      );
    } finally {
      setLoading(false);
    }
  }, [profileId, refreshKey]);

  useEffect(() => {
    void loadReadiness();
  }, [loadReadiness]);

  if (loading) {
    return (
      <div
        style={{
          backgroundColor: "var(--bg-surface)",
          border: "1px solid var(--border-color)",
          borderRadius: "var(--radius)",
          padding: "20px",
          fontSize: "13px",
          color: "var(--text-muted)",
        }}
      >
        Evaluating profile readiness...
      </div>
    );
  }

  if (error || !readiness) {
    return (
      <div
        style={{
          backgroundColor: "var(--danger-soft)",
          border: "1px solid #fecaca",
          borderRadius: "var(--radius)",
          padding: "16px",
          fontSize: "13px",
          color: "var(--danger)",
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
        }}
      >
        <span>{error || "Unable to load readiness score."}</span>
        <button
          type="button"
          onClick={() => void loadReadiness()}
          style={{
            border: "none",
            background: "transparent",
            color: "var(--danger)",
            fontWeight: 600,
            textDecoration: "underline",
          }}
        >
          Retry
        </button>
      </div>
    );
  }

  const scoreColor = getScoreColor(readiness.overall_score);

  return (
    <div
      style={{
        backgroundColor: "var(--bg-surface)",
        border: "1px solid var(--border-color)",
        borderRadius: "var(--radius)",
        padding: "20px",
        display: "flex",
        flexDirection: "column",
        gap: "16px",
      }}
    >
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          flexWrap: "wrap",
          gap: "12px",
        }}
      >
        <div>
          <h3 style={{ fontSize: "15px", fontWeight: 600 }}>
            Profile Readiness for Matching
          </h3>
          <p style={{ fontSize: "12px", color: "var(--text-muted)" }}>
            Measures profile completeness for job discovery and matching (not hiring probability).
          </p>
        </div>
        <div style={{ textAlign: "right" }}>
          <span style={{ fontSize: "24px", fontWeight: 700, color: scoreColor }}>
            {readiness.overall_score}
          </span>
          <span style={{ fontSize: "13px", color: "var(--text-muted)" }}> / 100</span>
          <div style={{ fontSize: "12px", fontWeight: 600, color: scoreColor }}>
            {readiness.readiness_label}
          </div>
        </div>
      </div>

      {/* Overall Progress Bar */}
      <div
        style={{
          width: "100%",
          height: "8px",
          borderRadius: "9999px",
          backgroundColor: "#e2e8f0",
          overflow: "hidden",
        }}
      >
        <div
          style={{
            width: `${readiness.overall_score}%`,
            height: "100%",
            backgroundColor: scoreColor,
            transition: "width 0.25s ease",
          }}
        />
      </div>

      {/* Section Breakdown */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))",
          gap: "12px",
        }}
      >
        {readiness.section_scores.map((sec) => {
          const pct = sec.max_score > 0 ? Math.round((sec.score / sec.max_score) * 100) : 0;
          return (
            <div
              key={sec.section}
              style={{
                padding: "10px 12px",
                borderRadius: "8px",
                backgroundColor: "#f8fafc",
                border: "1px solid var(--border-color)",
              }}
            >
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  fontSize: "12px",
                  fontWeight: 600,
                  marginBottom: "6px",
                }}
              >
                <span>{sec.section}</span>
                <span style={{ color: "var(--text-secondary)" }}>
                  {sec.score}/{sec.max_score}
                </span>
              </div>
              <div
                style={{
                  width: "100%",
                  height: "5px",
                  borderRadius: "9999px",
                  backgroundColor: "#e2e8f0",
                  overflow: "hidden",
                }}
              >
                <div
                  style={{
                    width: `${pct}%`,
                    height: "100%",
                    backgroundColor:
                      sec.status === "complete"
                        ? "var(--success)"
                        : sec.status === "partial"
                          ? "var(--warning)"
                          : "var(--danger)",
                  }}
                />
              </div>
            </div>
          );
        })}
      </div>

      {/* Recommendations */}
      {readiness.recommendations.length > 0 && (
        <div style={{ borderTop: "1px solid var(--border-color)", paddingTop: "12px" }}>
          <div style={{ fontSize: "13px", fontWeight: 600, marginBottom: "6px" }}>
            Recommendations to Improve Readiness
          </div>
          <ul
            style={{
              paddingLeft: "18px",
              fontSize: "13px",
              color: "var(--text-secondary)",
              display: "flex",
              flexDirection: "column",
              gap: "4px",
            }}
          >
            {readiness.recommendations.map((rec, idx) => (
              <li key={idx}>{rec}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
