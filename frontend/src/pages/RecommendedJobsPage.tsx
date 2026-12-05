import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ExternalLink, RefreshCw } from "lucide-react";
import {
  evaluateProfileJobMatch,
  evaluateProfileMatchesBatch,
  fetchProfileJobMatch,
  fetchProfileMatches,
  fetchProfiles,
  listApplications,
} from "../api/client";
import { JobTrackingControls } from "../components/applications/JobTrackingControls";
import {
  ActionStateBadge,
  ConfidenceBadge,
  EligibilityBadge,
} from "../components/matches/MatchBadges";
import { MatchDetailsPanel } from "../components/matches/MatchDetailsPanel";
import {
  ActionState,
  Application,
  BatchMatchResponse,
  CareerProfile,
  ConfidenceTier,
  EligibilityStatus,
  MatchSortOption,
  ProfileJobMatchResult,
} from "../types";

const PAGE_SIZE = 20;

function formatFreshness(item: ProfileJobMatchResult): string {
  const rf = item.ranking_factors;
  if (!rf || rf.freshness_status === "unknown" || rf.posted_age_days === null) {
    return "Posting date unknown";
  }
  const days = Math.floor(rf.posted_age_days);
  if (days <= 0) return "Posted today";
  if (days === 1) return "Posted 1 day ago";
  return `Posted ${days} days ago`;
}

function formatEnumLabel(value: string | null | undefined): string {
  if (!value || value === "unknown") return "";
  return value.replace(/_/g, " ");
}

export function RecommendedJobsPage() {
  const [profiles, setProfiles] = useState<CareerProfile[]>([]);
  const [selectedProfileId, setSelectedProfileId] = useState<number | null>(null);
  const [loadingProfiles, setLoadingProfiles] = useState(true);

  const [matches, setMatches] = useState<ProfileJobMatchResult[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [sortBy, setSortBy] = useState<MatchSortOption>("priority");

  const [loadingMatches, setLoadingMatches] = useState(false);
  const [evaluatingBatch, setEvaluatingBatch] = useState(false);
  const [reevaluatingJobId, setReevaluatingJobId] = useState<number | null>(null);

  const [error, setError] = useState<string | null>(null);
  const [batchSummary, setBatchSummary] = useState<BatchMatchResponse | null>(null);
  const [actionNotice, setActionNotice] = useState<string | null>(null);
  const [selectedMatch, setSelectedMatch] = useState<ProfileJobMatchResult | null>(null);
  const [panelReevaluateError, setPanelReevaluateError] = useState<string | null>(null);
  const [applicationsByJobId, setApplicationsByJobId] = useState<Record<number, Application>>({});

  // Client-side filters over the currently loaded page
  const [eligibilityFilter, setEligibilityFilter] = useState<EligibilityStatus | "all">("all");
  const [confidenceFilter, setConfidenceFilter] = useState<ConfidenceTier | "all">("all");
  const [actionFilter, setActionFilter] = useState<ActionState | "all">("all");
  const [currencyFilter, setCurrencyFilter] = useState<"all" | "current" | "stale">("all");

  const matchRequestSeq = useRef(0);
  const appRequestSeq = useRef(0);

  const loadProfiles = useCallback(async () => {
    setLoadingProfiles(true);
    setError(null);
    try {
      const data = await fetchProfiles();
      setProfiles(data);
      setSelectedProfileId((prev) => {
        if (prev !== null && data.some((p) => p.id === prev)) {
          return prev;
        }
        const active = data.find((p) => p.is_active) ?? data[0] ?? null;
        return active ? active.id : null;
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load career profiles.");
    } finally {
      setLoadingProfiles(false);
    }
  }, []);

  useEffect(() => {
    void loadProfiles();
  }, [loadProfiles]);

  const loadMatches = useCallback(async () => {
    if (selectedProfileId === null) {
      setMatches([]);
      setTotal(0);
      return;
    }

    const requestId = ++matchRequestSeq.current;
    setLoadingMatches(true);
    setError(null);
    try {
      const data = await fetchProfileMatches(selectedProfileId, {
        sort_by: sortBy,
        limit: PAGE_SIZE,
        offset,
      });
      if (requestId !== matchRequestSeq.current) return;
      setMatches(data.items);
      setTotal(data.total);
    } catch (err) {
      if (requestId !== matchRequestSeq.current) return;
      setError(err instanceof Error ? err.message : "Failed to load match results.");
    } finally {
      if (requestId === matchRequestSeq.current) {
        setLoadingMatches(false);
      }
    }
  }, [selectedProfileId, sortBy, offset]);

  const loadApplications = useCallback(async () => {
    if (selectedProfileId === null) {
      setApplicationsByJobId({});
      return;
    }
    const seq = ++appRequestSeq.current;
    try {
      const res = await listApplications(selectedProfileId, { limit: 100 });
      if (seq !== appRequestSeq.current) return;
      const map: Record<number, Application> = {};
      for (const app of res.items) {
        map[app.job_id] = app;
      }
      setApplicationsByJobId(map);
    } catch {
      // Keep match list usable if applications lookup fails transiently
    }
  }, [selectedProfileId]);

  useEffect(() => {
    void loadMatches();
  }, [loadMatches]);

  useEffect(() => {
    void loadApplications();
  }, [loadApplications]);

  const handleProfileChange = (nextProfileId: number) => {
    if (nextProfileId === selectedProfileId) return;
    setMatches([]);
    setTotal(0);
    setOffset(0);
    setApplicationsByJobId({});
    setSelectedMatch(null);
    setPanelReevaluateError(null);
    setBatchSummary(null);
    setActionNotice(null);
    setSelectedProfileId(nextProfileId);
  };

  const handleSortChange = (nextSort: MatchSortOption) => {
    setOffset(0);
    setSortBy(nextSort);
  };

  const handleEvaluateBatch = async (force: boolean) => {
    if (selectedProfileId === null || evaluatingBatch || reevaluatingJobId !== null) return;
    setEvaluatingBatch(true);
    setError(null);
    setBatchSummary(null);
    setActionNotice(null);
    setSelectedMatch(null);
    try {
      const res = await evaluateProfileMatchesBatch(selectedProfileId, {
        limit: PAGE_SIZE,
        force,
      });
      setBatchSummary(res);
      setOffset(0);
      await loadMatches();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Batch match evaluation failed.");
    } finally {
      setEvaluatingBatch(false);
    }
  };

  const handleReevaluateSingle = async (jobId: number) => {
    if (selectedProfileId === null || evaluatingBatch || reevaluatingJobId !== null) return;
    setReevaluatingJobId(jobId);
    setError(null);
    setPanelReevaluateError(null);
    setActionNotice(null);
    try {
      const updated = await evaluateProfileJobMatch(selectedProfileId, jobId);
      setActionNotice(`Re-evaluated match for job #${jobId}.`);
      setSelectedMatch((prev) =>
        prev && prev.job_id === jobId ? updated : prev
      );
      await loadMatches();
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to re-evaluate job match.";
      setError(msg);
      setPanelReevaluateError(msg);
    } finally {
      setReevaluatingJobId(null);
    }
  };

  const handleApplicationChanged = async (jobId: number, updated: Application | null) => {
    if (selectedProfileId === null) return;
    setApplicationsByJobId((prev) => {
      const next = { ...prev };
      if (updated) {
        next[jobId] = updated;
      } else {
        delete next[jobId];
      }
      return next;
    });
    if (selectedMatch && selectedMatch.job_id === jobId) {
      try {
        const fresh = await fetchProfileJobMatch(selectedProfileId, jobId);
        setSelectedMatch(fresh);
      } catch {
        // Ignore if match was not persisted
      }
    }
    await loadMatches();
  };

  const pageMetrics = useMemo(() => {
    const activeCount = matches.filter(
      (m) => m.ranking_factors?.action_state === "active"
    ).length;
    const savedCount = matches.filter(
      (m) => m.ranking_factors?.action_state === "saved"
    ).length;
    const staleCount = matches.filter((m) => !m.is_current).length;
    return { activeCount, savedCount, staleCount };
  }, [matches]);

  const filteredMatches = useMemo(() => {
    return matches.filter((item) => {
      if (
        eligibilityFilter !== "all" &&
        item.eligibility_assessment?.status !== eligibilityFilter
      ) {
        return false;
      }
      if (
        confidenceFilter !== "all" &&
        item.score_breakdown?.confidence_tier !== confidenceFilter
      ) {
        return false;
      }
      if (
        actionFilter !== "all" &&
        item.ranking_factors?.action_state !== actionFilter
      ) {
        return false;
      }
      if (currencyFilter === "current" && !item.is_current) return false;
      if (currencyFilter === "stale" && item.is_current) return false;
      return true;
    });
  }, [matches, eligibilityFilter, confidenceFilter, actionFilter, currencyFilter]);

  const hasActivePageFilters =
    eligibilityFilter !== "all" ||
    confidenceFilter !== "all" ||
    actionFilter !== "all" ||
    currencyFilter !== "all";

  const currentPage = Math.floor(offset / PAGE_SIZE) + 1;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const busy = evaluatingBatch || reevaluatingJobId !== null;

  if (loadingProfiles) {
    return (
      <div style={{ fontSize: "14px", color: "var(--text-secondary)" }}>
        Loading career profiles...
      </div>
    );
  }

  if (profiles.length === 0) {
    return (
      <div
        style={{
          backgroundColor: "var(--bg-surface)",
          border: "1px solid var(--border-color)",
          borderRadius: "var(--radius)",
          padding: "28px",
        }}
      >
        <h2 style={{ fontSize: "18px", fontWeight: 700, marginBottom: "8px" }}>
          No Career Profiles Found
        </h2>
        <p style={{ fontSize: "14px", color: "var(--text-secondary)" }}>
          Create a career profile in <strong>My Profile</strong> first so JobRadar AI can
          evaluate job compatibility and application priority against your target roles and skills.
        </p>
      </div>
    );
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "20px" }}>
      {/* Header & Profile / Evaluation Controls */}
      <div
        style={{
          backgroundColor: "var(--bg-surface)",
          border: "1px solid var(--border-color)",
          borderRadius: "var(--radius)",
          padding: "20px",
          display: "flex",
          justifyContent: "space-between",
          alignItems: "flex-start",
          gap: "16px",
          flexWrap: "wrap",
        }}
      >
        <div style={{ maxWidth: "620px" }}>
          <h2 style={{ fontSize: "20px", fontWeight: 700, marginBottom: "4px" }}>
            Recommended Matches
          </h2>
          <p style={{ fontSize: "13px", color: "var(--text-secondary)" }}>
            Jobs evaluated and ranked for the selected career profile. Compatibility scores reflect
            structured evidence alignment (not hiring probability); priority scores reflect
            freshness, eligibility, and application status.
          </p>
        </div>

        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: "10px",
            flexWrap: "wrap",
          }}
        >
          <label style={{ fontSize: "13px", color: "var(--text-secondary)", fontWeight: 500 }}>
            Profile:{" "}
            <select
              aria-label="Select career profile"
              value={selectedProfileId ?? ""}
              disabled={busy}
              onChange={(e) => handleProfileChange(Number(e.target.value))}
              style={{
                padding: "7px 10px",
                borderRadius: "6px",
                border: "1px solid var(--border-color)",
                backgroundColor: "var(--bg-surface)",
                fontSize: "13px",
                fontWeight: 600,
              }}
            >
              {profiles.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.profile_name}
                  {p.is_active ? " (Active)" : ""}
                </option>
              ))}
            </select>
          </label>

          <button
            type="button"
            disabled={loadingMatches || busy}
            onClick={() => void loadMatches()}
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: "6px",
              padding: "7px 12px",
              borderRadius: "6px",
              border: "1px solid var(--border-color)",
              backgroundColor: "var(--bg-surface)",
              fontSize: "13px",
              fontWeight: 600,
            }}
          >
            <RefreshCw size={14} />
            Refresh
          </button>

          <button
            type="button"
            disabled={busy || selectedProfileId === null}
            onClick={() => void handleEvaluateBatch(false)}
            style={{
              padding: "7px 14px",
              borderRadius: "6px",
              border: "none",
              backgroundColor: "var(--accent)",
              color: "#ffffff",
              fontSize: "13px",
              fontWeight: 600,
              opacity: busy ? 0.7 : 1,
            }}
          >
            {evaluatingBatch ? "Evaluating..." : "Evaluate Batch"}
          </button>

          <button
            type="button"
            disabled={busy || selectedProfileId === null}
            onClick={() => void handleEvaluateBatch(true)}
            style={{
              padding: "7px 12px",
              borderRadius: "6px",
              border: "1px solid var(--border-color)",
              backgroundColor: "var(--bg-surface)",
              fontSize: "13px",
              fontWeight: 600,
              opacity: busy ? 0.7 : 1,
            }}
          >
            Force Re-evaluate
          </button>
        </div>
      </div>

      {/* Summary Metrics */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))",
          gap: "12px",
        }}
      >
        {[
          { label: "Total Evaluated Matches", value: total, sub: "Persisted for profile" },
          { label: "Active Recommendations", value: pageMetrics.activeCount, sub: "On current page" },
          { label: "Saved Jobs", value: pageMetrics.savedCount, sub: "On current page" },
          {
            label: "Require Re-evaluation",
            value: pageMetrics.staleCount,
            sub: "Stale or outdated on page",
          },
        ].map((card) => (
          <div
            key={card.label}
            style={{
              backgroundColor: "var(--bg-surface)",
              border: "1px solid var(--border-color)",
              borderRadius: "var(--radius)",
              padding: "16px",
            }}
          >
            <div style={{ fontSize: "12px", color: "var(--text-secondary)", fontWeight: 500 }}>
              {card.label}
            </div>
            <div style={{ fontSize: "24px", fontWeight: 700, marginTop: "4px" }}>
              {card.value}
            </div>
            <div style={{ fontSize: "11px", color: "var(--text-muted)" }}>{card.sub}</div>
          </div>
        ))}
      </div>

      {/* Feedback Banners */}
      {error && (
        <div
          style={{
            padding: "12px 16px",
            borderRadius: "8px",
            backgroundColor: "var(--danger-soft)",
            color: "var(--danger)",
            fontSize: "13px",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: "12px",
          }}
        >
          <span>{error}</span>
          <button
            type="button"
            onClick={() => void loadMatches()}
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
      )}

      {batchSummary && (
        <div
          style={{
            padding: "12px 16px",
            borderRadius: "8px",
            backgroundColor:
              batchSummary.failed_count > 0 ? "var(--warning-soft)" : "var(--success-soft)",
            color: batchSummary.failed_count > 0 ? "var(--warning)" : "var(--success)",
            fontSize: "13px",
            fontWeight: 500,
          }}
        >
          Batch evaluation finished: {batchSummary.processed_count} processed,{" "}
          {batchSummary.skipped_count} skipped (already current), {batchSummary.failed_count}{" "}
          failed.
        </div>
      )}

      {actionNotice && (
        <div
          style={{
            padding: "10px 16px",
            borderRadius: "8px",
            backgroundColor: "var(--success-soft)",
            color: "var(--success)",
            fontSize: "13px",
            fontWeight: 500,
          }}
        >
          {actionNotice}
        </div>
      )}

      {/* Server-side Sort + Client-side Page Filters */}
      <div
        style={{
          backgroundColor: "var(--bg-surface)",
          border: "1px solid var(--border-color)",
          borderRadius: "var(--radius)",
          padding: "14px 16px",
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          gap: "12px",
          flexWrap: "wrap",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: "10px", flexWrap: "wrap" }}>
          <span style={{ fontSize: "12px", fontWeight: 700, color: "var(--text-secondary)" }}>
            Sort (Server):
          </span>
          <select
            aria-label="Sort matches"
            value={sortBy}
            onChange={(e) => handleSortChange(e.target.value as MatchSortOption)}
            style={{
              padding: "6px 10px",
              borderRadius: "6px",
              border: "1px solid var(--border-color)",
              backgroundColor: "var(--bg-surface)",
              fontSize: "13px",
            }}
          >
            <option value="priority">Priority Rank / Score</option>
            <option value="match">Match Score (Compatibility)</option>
            <option value="evaluated_at">Recently Evaluated</option>
          </select>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
          <span style={{ fontSize: "12px", fontWeight: 700, color: "var(--text-secondary)" }}>
            Filter (Current Page):
          </span>
          <select
            aria-label="Filter by eligibility"
            value={eligibilityFilter}
            onChange={(e) =>
              setEligibilityFilter(e.target.value as EligibilityStatus | "all")
            }
            style={{
              padding: "6px 8px",
              borderRadius: "6px",
              border: "1px solid var(--border-color)",
              backgroundColor: "var(--bg-surface)",
              fontSize: "12px",
            }}
          >
            <option value="all">All Eligibility</option>
            <option value="likely_eligible">Likely Eligible</option>
            <option value="potential_concern">Potential Concern</option>
            <option value="likely_ineligible">Likely Ineligible</option>
            <option value="insufficient_information">Eligibility Unknown</option>
          </select>

          <select
            aria-label="Filter by confidence"
            value={confidenceFilter}
            onChange={(e) => setConfidenceFilter(e.target.value as ConfidenceTier | "all")}
            style={{
              padding: "6px 8px",
              borderRadius: "6px",
              border: "1px solid var(--border-color)",
              backgroundColor: "var(--bg-surface)",
              fontSize: "12px",
            }}
          >
            <option value="all">All Confidence</option>
            <option value="high">High Confidence</option>
            <option value="medium">Medium Confidence</option>
            <option value="low">Low Confidence</option>
            <option value="insufficient">Insufficient</option>
          </select>

          <select
            aria-label="Filter by action state"
            value={actionFilter}
            onChange={(e) => setActionFilter(e.target.value as ActionState | "all")}
            style={{
              padding: "6px 8px",
              borderRadius: "6px",
              border: "1px solid var(--border-color)",
              backgroundColor: "var(--bg-surface)",
              fontSize: "12px",
            }}
          >
            <option value="all">All States</option>
            <option value="active">Actionable</option>
            <option value="saved">Saved</option>
            <option value="already_handled">Already Handled</option>
            <option value="closed">Closed / Expired</option>
            <option value="insufficient_evidence">Insufficient Evidence</option>
          </select>

          <select
            aria-label="Filter by currency"
            value={currencyFilter}
            onChange={(e) =>
              setCurrencyFilter(e.target.value as "all" | "current" | "stale")
            }
            style={{
              padding: "6px 8px",
              borderRadius: "6px",
              border: "1px solid var(--border-color)",
              backgroundColor: "var(--bg-surface)",
              fontSize: "12px",
            }}
          >
            <option value="all">Current & Stale</option>
            <option value="current">Current Only</option>
            <option value="stale">Needs Re-evaluation</option>
          </select>

          {hasActivePageFilters && (
            <button
              type="button"
              onClick={() => {
                setEligibilityFilter("all");
                setConfidenceFilter("all");
                setActionFilter("all");
                setCurrencyFilter("all");
              }}
              style={{
                border: "none",
                background: "transparent",
                color: "var(--accent)",
                fontSize: "12px",
                fontWeight: 600,
              }}
            >
              Clear
            </button>
          )}
        </div>
      </div>

      {/* Match Details Panel or Match List */}
      {selectedMatch ? (
        <MatchDetailsPanel
          match={selectedMatch}
          reevaluating={reevaluatingJobId === selectedMatch.job_id}
          reevaluateError={panelReevaluateError}
          onReevaluate={(jobId) => void handleReevaluateSingle(jobId)}
          onClose={() => {
            setSelectedMatch(null);
            setPanelReevaluateError(null);
          }}
          application={applicationsByJobId[selectedMatch.job_id] ?? null}
          onApplicationChanged={(updated) =>
            handleApplicationChanged(selectedMatch.job_id, updated)
          }
        />
      ) : loadingMatches ? (
        <div style={{ fontSize: "14px", color: "var(--text-secondary)" }}>
          Loading evaluated matches...
        </div>
      ) : total === 0 ? (
        <div
          style={{
            backgroundColor: "var(--bg-surface)",
            border: "1px solid var(--border-color)",
            borderRadius: "var(--radius)",
            padding: "32px",
            textAlign: "center",
          }}
        >
          <h3 style={{ fontSize: "16px", fontWeight: 600, marginBottom: "8px" }}>
            No Matches Evaluated Yet
          </h3>
          <p style={{ fontSize: "13px", color: "var(--text-secondary)", marginBottom: "16px" }}>
            Run batch evaluation to score and rank active job listings against this career profile.
          </p>
          <button
            type="button"
            disabled={busy}
            onClick={() => void handleEvaluateBatch(false)}
            style={{
              padding: "8px 16px",
              borderRadius: "6px",
              border: "none",
              backgroundColor: "var(--accent)",
              color: "#ffffff",
              fontSize: "13px",
              fontWeight: 600,
            }}
          >
            Evaluate Batch Now
          </button>
        </div>
      ) : filteredMatches.length === 0 ? (
        <div
          style={{
            backgroundColor: "var(--bg-surface)",
            border: "1px solid var(--border-color)",
            borderRadius: "var(--radius)",
            padding: "24px",
            fontSize: "13px",
            color: "var(--text-secondary)",
          }}
        >
          No matches on this page match your selected filters.
        </div>
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: "12px" }}>
          {filteredMatches.map((item) => {
            const actionState = item.ranking_factors?.action_state;
            const isSuppressed =
              actionState === "already_handled" || actionState === "closed";
            const remoteLabel = formatEnumLabel(item.location_analysis.job_remote_type);
            const empLabel = formatEnumLabel(item.employment_analysis.job_employment_type);
            const company = item.job_summary?.company || "Company unspecified";

            return (
              <div
                key={`${item.profile_id}-${item.job_id}`}
                style={{
                  backgroundColor: isSuppressed ? "#f8fafc" : "var(--bg-surface)",
                  border: "1px solid var(--border-color)",
                  borderRadius: "var(--radius)",
                  padding: "20px",
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "flex-start",
                  gap: "20px",
                  flexWrap: "wrap",
                  opacity: isSuppressed ? 0.85 : 1,
                }}
              >
                <div style={{ flex: "1 1 420px", minWidth: 0 }}>
                  <div
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: "8px",
                      flexWrap: "wrap",
                      marginBottom: "6px",
                    }}
                  >
                    <span
                      style={{
                        fontSize: "12px",
                        fontWeight: 700,
                        color:
                          item.priority_rank !== null
                            ? "var(--accent)"
                            : "var(--text-secondary)",
                        backgroundColor:
                          item.priority_rank !== null ? "var(--accent-soft)" : "#f1f5f9",
                        padding: "2px 8px",
                        borderRadius: "6px",
                      }}
                    >
                      {item.priority_rank !== null
                        ? `#${item.priority_rank} Priority`
                        : "Not Ranked"}
                    </span>

                    {actionState && <ActionStateBadge state={actionState} />}
                    {item.eligibility_assessment && (
                      <EligibilityBadge status={item.eligibility_assessment.status} />
                    )}
                    {item.score_breakdown && (
                      <ConfidenceBadge tier={item.score_breakdown.confidence_tier} />
                    )}
                    {!item.is_current && (
                      <span
                        style={{
                          fontSize: "12px",
                          fontWeight: 600,
                          color: "var(--warning)",
                          backgroundColor: "var(--warning-soft)",
                          padding: "2px 8px",
                          borderRadius: "9999px",
                        }}
                      >
                        Stale / Outdated
                      </span>
                    )}
                  </div>

                  <h3 style={{ fontSize: "16px", fontWeight: 700, marginBottom: "4px" }}>
                    {item.role_analysis.job_title}
                  </h3>

                  <div
                    style={{
                      fontSize: "13px",
                      color: "var(--text-secondary)",
                      marginBottom: "8px",
                    }}
                  >
                    <strong>{company}</strong>
                    {item.location_analysis.job_location
                      ? ` · ${item.location_analysis.job_location}`
                      : ""}
                    {remoteLabel ? ` · ${remoteLabel}` : ""}
                    {empLabel ? ` · ${empLabel}` : ""}
                  </div>

                  <div style={{ fontSize: "12px", color: "var(--text-muted)", marginBottom: "10px" }}>
                    {formatFreshness(item)} · Evaluated{" "}
                    {new Date(item.evaluated_at).toLocaleDateString()}
                  </div>

                  {item.positive_factors.length > 0 && (
                    <div style={{ fontSize: "13px", color: "var(--text-secondary)" }}>
                      {item.positive_factors[0]}
                    </div>
                  )}
                </div>

                {/* Scores & Actions */}
                <div
                  style={{
                    display: "flex",
                    flexDirection: "column",
                    alignItems: "flex-end",
                    gap: "12px",
                    minWidth: "220px",
                  }}
                >
                  <div style={{ display: "flex", gap: "20px", alignItems: "baseline" }}>
                    <div style={{ textAlign: "right" }}>
                      <div
                        style={{
                          fontSize: "20px",
                          fontWeight: 700,
                          color:
                            item.match_score !== null
                              ? "var(--text-primary)"
                              : "var(--text-muted)",
                        }}
                      >
                        {item.match_score !== null
                          ? `${Math.round(item.match_score)}%`
                          : "Insufficient Data"}
                      </div>
                      <div style={{ fontSize: "11px", color: "var(--text-muted)" }}>
                        Compatibility
                      </div>
                    </div>

                    <div style={{ textAlign: "right" }}>
                      <div
                        style={{
                          fontSize: "20px",
                          fontWeight: 700,
                          color:
                            item.priority_score !== null && item.priority_score > 0
                              ? "var(--accent)"
                              : "var(--text-muted)",
                        }}
                      >
                        {item.priority_score !== null
                          ? item.priority_score.toFixed(1)
                          : "Not Ranked"}
                      </div>
                      <div style={{ fontSize: "11px", color: "var(--text-muted)" }}>
                        Application Priority
                      </div>
                    </div>
                  </div>

                  <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", justifyContent: "flex-end" }}>
                    {item.job_summary?.url && (
                      <a
                        href={item.job_summary.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        style={{
                          display: "inline-flex",
                          alignItems: "center",
                          gap: "4px",
                          padding: "5px 10px",
                          borderRadius: "6px",
                          border: "1px solid var(--border-color)",
                          fontSize: "12px",
                          fontWeight: 600,
                          color: "var(--text-primary)",
                          textDecoration: "none",
                        }}
                      >
                        Listing <ExternalLink size={12} />
                      </a>
                    )}

                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleReevaluateSingle(item.job_id)}
                      style={{
                        padding: "5px 10px",
                        borderRadius: "6px",
                        border: "1px solid var(--border-color)",
                        backgroundColor: !item.is_current
                          ? "var(--warning-soft)"
                          : "var(--bg-surface)",
                        color: !item.is_current ? "var(--warning)" : "var(--text-primary)",
                        fontSize: "12px",
                        fontWeight: 600,
                      }}
                    >
                      {reevaluatingJobId === item.job_id ? "Updating..." : "Re-evaluate"}
                    </button>

                    <button
                      type="button"
                      onClick={() => {
                        setPanelReevaluateError(null);
                        setSelectedMatch(item);
                      }}
                      style={{
                        padding: "5px 10px",
                        borderRadius: "6px",
                        border: "none",
                        backgroundColor: "var(--accent-soft)",
                        color: "var(--accent)",
                        fontSize: "12px",
                        fontWeight: 600,
                      }}
                    >
                      View Match Details
                    </button>
                  </div>

                  {selectedProfileId !== null && (
                    <JobTrackingControls
                      profileId={selectedProfileId}
                      jobId={item.job_id}
                      application={applicationsByJobId[item.job_id] ?? null}
                      onChanged={(updated) => handleApplicationChanged(item.job_id, updated)}
                      compact
                    />
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Server-side Pagination */}
      {total > 0 && (
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            padding: "8px 4px",
            fontSize: "13px",
            color: "var(--text-secondary)",
          }}
        >
          <span>
            Showing {offset + 1}–{Math.min(offset + PAGE_SIZE, total)} of {total} evaluated
            matches (Page {currentPage} of {totalPages})
          </span>
          <div style={{ display: "flex", gap: "8px" }}>
            <button
              type="button"
              disabled={offset === 0 || loadingMatches}
              onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
              style={{
                padding: "6px 12px",
                borderRadius: "6px",
                border: "1px solid var(--border-color)",
                backgroundColor: "var(--bg-surface)",
                fontSize: "12px",
                fontWeight: 600,
                opacity: offset === 0 ? 0.5 : 1,
              }}
            >
              Previous
            </button>
            <button
              type="button"
              disabled={offset + PAGE_SIZE >= total || loadingMatches}
              onClick={() => setOffset(offset + PAGE_SIZE)}
              style={{
                padding: "6px 12px",
                borderRadius: "6px",
                border: "1px solid var(--border-color)",
                backgroundColor: "var(--bg-surface)",
                fontSize: "12px",
                fontWeight: 600,
                opacity: offset + PAGE_SIZE >= total ? 0.5 : 1,
              }}
            >
              Next
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
