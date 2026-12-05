import { useCallback, useEffect, useState } from "react";
import { fetchJobStats } from "../api/client";
import { JobStats } from "../types";

export function OverviewPage() {
  const [stats, setStats] = useState<JobStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadStats = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchJobStats();
      setStats(data);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load dashboard statistics"
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadStats();
  }, [loadStats]);

  if (loading) {
    return (
      <div style={{ fontSize: "14px", color: "var(--text-secondary)" }}>
        Loading dashboard statistics...
      </div>
    );
  }

  if (error || !stats) {
    return (
      <div
        style={{
          padding: "14px 16px",
          borderRadius: "8px",
          backgroundColor: "var(--danger-soft)",
          color: "var(--danger)",
          fontSize: "13px",
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
        }}
      >
        <span>{error || "Unable to load dashboard statistics."}</span>
        <button
          type="button"
          onClick={() => void loadStats()}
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

  const summaryCards = [
    {
      label: "Total Jobs",
      value: stats.total_jobs,
      sub: "In shared discovery pool",
    },
    {
      label: "Active Jobs",
      value: stats.active_jobs,
      sub: `${stats.expired_jobs} expired`,
    },
    {
      label: "Added Last 7 Days",
      value: stats.recent_jobs_7d,
      sub: "Recently ingested",
    },
    {
      label: "Archived Jobs",
      value: stats.archived_jobs,
      sub: "Preserved history",
    },
  ];

  const arrangementRows = [
    { label: "Remote", count: stats.remote_jobs, color: "var(--success)" },
    { label: "Hybrid", count: stats.hybrid_jobs, color: "var(--accent)" },
    { label: "Onsite", count: stats.onsite_jobs, color: "var(--warning)" },
    { label: "Unknown", count: stats.unknown_arrangement_jobs, color: "var(--text-muted)" },
  ];

  const employmentEntries = Object.entries(stats.employment_type_breakdown).sort(
    (a, b) => b[1] - a[1]
  );

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "24px" }}>
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))",
          gap: "16px",
        }}
      >
        {summaryCards.map((card) => (
          <div
            key={card.label}
            style={{
              backgroundColor: "var(--bg-surface)",
              border: "1px solid var(--border-color)",
              borderRadius: "var(--radius)",
              padding: "20px",
            }}
          >
            <div style={{ fontSize: "13px", color: "var(--text-secondary)", fontWeight: 500 }}>
              {card.label}
            </div>
            <div style={{ fontSize: "28px", fontWeight: 700, margin: "6px 0 4px" }}>
              {card.value}
            </div>
            <div style={{ fontSize: "12px", color: "var(--text-muted)" }}>{card.sub}</div>
          </div>
        ))}
      </div>

      {stats.total_jobs === 0 ? (
        <div
          style={{
            backgroundColor: "var(--bg-surface)",
            border: "1px solid var(--border-color)",
            borderRadius: "var(--radius)",
            padding: "28px",
            textAlign: "center",
            fontSize: "14px",
            color: "var(--text-secondary)",
          }}
        >
          No jobs in the database yet. Add jobs from the <strong>All Jobs</strong> page to see distribution metrics.
        </div>
      ) : (
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))",
            gap: "16px",
          }}
        >
          {/* Work Arrangement Breakdown */}
          <div
            style={{
              backgroundColor: "var(--bg-surface)",
              border: "1px solid var(--border-color)",
              borderRadius: "var(--radius)",
              padding: "20px",
              display: "flex",
              flexDirection: "column",
              gap: "12px",
            }}
          >
            <h2 style={{ fontSize: "15px", fontWeight: 600 }}>
              Work Arrangement Distribution
            </h2>
            {arrangementRows.map((row) => {
              const pct =
                stats.total_jobs > 0
                  ? Math.round((row.count / stats.total_jobs) * 100)
                  : 0;
              return (
                <div key={row.label} style={{ display: "flex", flexDirection: "column", gap: "4px" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", fontSize: "13px" }}>
                    <span style={{ fontWeight: 500 }}>{row.label}</span>
                    <span style={{ color: "var(--text-secondary)" }}>
                      {row.count} ({pct}%)
                    </span>
                  </div>
                  <div
                    style={{
                      width: "100%",
                      height: "6px",
                      borderRadius: "9999px",
                      backgroundColor: "#e2e8f0",
                      overflow: "hidden",
                    }}
                  >
                    <div
                      style={{
                        width: `${pct}%`,
                        height: "100%",
                        backgroundColor: row.color,
                      }}
                    />
                  </div>
                </div>
              );
            })}
          </div>

          {/* Employment Type Breakdown */}
          <div
            style={{
              backgroundColor: "var(--bg-surface)",
              border: "1px solid var(--border-color)",
              borderRadius: "var(--radius)",
              padding: "20px",
              display: "flex",
              flexDirection: "column",
              gap: "12px",
            }}
          >
            <h2 style={{ fontSize: "15px", fontWeight: 600 }}>
              Employment Type Breakdown
            </h2>
            {employmentEntries.map(([empType, count]) => {
              const pct =
                stats.total_jobs > 0
                  ? Math.round((count / stats.total_jobs) * 100)
                  : 0;
              return (
                <div
                  key={empType}
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    paddingBottom: "8px",
                    borderBottom: "1px solid var(--border-color)",
                    fontSize: "13px",
                  }}
                >
                  <span style={{ textTransform: "capitalize", fontWeight: 500 }}>
                    {empType}
                  </span>
                  <span style={{ color: "var(--text-secondary)" }}>
                    {count} ({pct}%)
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
