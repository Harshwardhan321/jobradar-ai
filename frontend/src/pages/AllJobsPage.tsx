import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import {
  createJob,
  deleteJob,
  fetchJobs,
  fetchProfiles,
  listApplications,
  updateJob,
} from "../api/client";
import { StatusBadge } from "../components/common/StatusBadge";
import { JobDetailsPanel } from "../components/jobs/JobDetailsPanel";
import { JobForm } from "../components/jobs/JobForm";
import {
  Application,
  CareerProfile,
  EmploymentType,
  Job,
  JobCreate,
  JobSortOption,
  JobStatus,
  WorkArrangement,
} from "../types";

type PageMode = "list" | "create" | "edit" | "details";

const PAGE_SIZE = 10;

function formatDate(iso: string | null): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

function statusBadgeStyle(status: JobStatus) {
  if (status === "active") {
    return { bg: "var(--success-soft)", color: "var(--success)" };
  }
  if (status === "expired") {
    return { bg: "var(--warning-soft)", color: "var(--warning)" };
  }
  return { bg: "#f1f5f9", color: "var(--text-secondary)" };
}

export function AllJobsPage() {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  const [mode, setMode] = useState<PageMode>("list");
  const [selectedJob, setSelectedJob] = useState<Job | null>(null);
  const [confirmDeleteJob, setConfirmDeleteJob] = useState<Job | null>(null);

  const [profiles, setProfiles] = useState<CareerProfile[]>([]);
  const [selectedProfileId, setSelectedProfileId] = useState<number | null>(null);
  const [applicationsByJobId, setApplicationsByJobId] = useState<Record<number, Application>>({});
  const appRequestSeq = useRef(0);

  // Filter inputs (draft) vs applied filters
  const [searchInput, setSearchInput] = useState("");
  const [companyInput, setCompanyInput] = useState("");
  const [locationInput, setLocationInput] = useState("");
  const [statusInput, setStatusInput] = useState<JobStatus | "">("");
  const [remoteInput, setRemoteInput] = useState<WorkArrangement | "">("");
  const [employmentInput, setEmploymentInput] = useState<EmploymentType | "">("");
  const [sortBy, setSortBy] = useState<JobSortOption>("newest");

  const [appliedFilters, setAppliedFilters] = useState<{
    search: string;
    company: string;
    location: string;
    status: JobStatus | "";
    remote_type: WorkArrangement | "";
    employment_type: EmploymentType | "";
  }>({
    search: "",
    company: "",
    location: "",
    status: "",
    remote_type: "",
    employment_type: "",
  });

  const hasActiveFilters = Boolean(
    appliedFilters.search ||
      appliedFilters.company ||
      appliedFilters.location ||
      appliedFilters.status ||
      appliedFilters.remote_type ||
      appliedFilters.employment_type
  );

  const loadJobs = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchJobs({
        search: appliedFilters.search || undefined,
        company: appliedFilters.company || undefined,
        location: appliedFilters.location || undefined,
        status: appliedFilters.status || undefined,
        remote_type: appliedFilters.remote_type || undefined,
        employment_type: appliedFilters.employment_type || undefined,
        sort_by: sortBy,
        limit: PAGE_SIZE,
        offset,
      });
      setJobs(data.items);
      setTotal(data.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load jobs");
    } finally {
      setLoading(false);
    }
  }, [appliedFilters, offset, sortBy]);

  useEffect(() => {
    void loadJobs();
  }, [loadJobs]);

  useEffect(() => {
    fetchProfiles()
      .then((data) => {
        setProfiles(data);
        const active = data.find((p) => p.is_active) ?? data[0] ?? null;
        setSelectedProfileId(active ? active.id : null);
      })
      .catch(() => {
        // Ignore profile load error on shared jobs page
      });
  }, []);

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
      // Keep jobs list usable if applications lookup fails
    }
  }, [selectedProfileId]);

  useEffect(() => {
    void loadApplications();
  }, [loadApplications]);

  const handleApplicationChanged = (jobId: number, updated: Application | null) => {
    setApplicationsByJobId((prev) => {
      const next = { ...prev };
      if (updated) {
        next[jobId] = updated;
      } else {
        delete next[jobId];
      }
      return next;
    });
  };

  const handleApplyFilters = (e: FormEvent) => {
    e.preventDefault();
    setOffset(0);
    setAppliedFilters({
      search: searchInput.trim(),
      company: companyInput.trim(),
      location: locationInput.trim(),
      status: statusInput,
      remote_type: remoteInput,
      employment_type: employmentInput,
    });
  };

  const handleResetFilters = () => {
    setSearchInput("");
    setCompanyInput("");
    setLocationInput("");
    setStatusInput("");
    setRemoteInput("");
    setEmploymentInput("");
    setSortBy("newest");
    setOffset(0);
    setAppliedFilters({
      search: "",
      company: "",
      location: "",
      status: "",
      remote_type: "",
      employment_type: "",
    });
  };

  const handleSaveJob = async (payload: JobCreate) => {
    setSubmitting(true);
    setError(null);
    setSuccessMessage(null);
    try {
      if (mode === "edit" && selectedJob) {
        const updated = await updateJob(selectedJob.id, payload);
        setSelectedJob(updated);
        setSuccessMessage(`Updated job "${updated.title}".`);
      } else {
        const created = await createJob(payload);
        setSuccessMessage(`Added job "${created.title}" at ${created.company}.`);
      }
      setMode("list");
      await loadJobs();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save job");
    } finally {
      setSubmitting(false);
    }
  };

  const handleDeleteOrArchive = async (job: Job) => {
    setError(null);
    setSuccessMessage(null);
    try {
      const res = await deleteJob(job.id);
      setConfirmDeleteJob(null);
      if (selectedJob?.id === job.id) {
        setSelectedJob(null);
        setMode("list");
      }
      setSuccessMessage(
        res.action === "archived"
          ? `Archived "${job.title}" to preserve matching/application history.`
          : `Deleted "${job.title}".`
      );
      await loadJobs();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete job");
    }
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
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
          }}
        >
          <span>{error}</span>
          <button
            type="button"
            onClick={() => void loadJobs()}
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

      {successMessage && (
        <div
          style={{
            padding: "12px 16px",
            borderRadius: "8px",
            backgroundColor: "var(--success-soft)",
            color: "var(--success)",
            fontSize: "13px",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
          }}
        >
          <span>{successMessage}</span>
          <button
            type="button"
            onClick={() => setSuccessMessage(null)}
            style={{
              border: "none",
              background: "transparent",
              color: "var(--success)",
              fontWeight: 600,
            }}
          >
            Dismiss
          </button>
        </div>
      )}

      {confirmDeleteJob && (
        <div
          style={{
            padding: "14px 16px",
            borderRadius: "8px",
            backgroundColor: "var(--danger-soft)",
            border: "1px solid #fecaca",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: "12px",
          }}
        >
          <span style={{ fontSize: "13px", color: "var(--danger)", fontWeight: 500 }}>
            Delete or archive "{confirmDeleteJob.title}" at {confirmDeleteJob.company}? Jobs with matching or application history are archived automatically.
          </span>
          <div style={{ display: "flex", gap: "8px" }}>
            <button
              type="button"
              onClick={() => setConfirmDeleteJob(null)}
              style={{
                padding: "5px 12px",
                borderRadius: "6px",
                border: "1px solid var(--border-color)",
                backgroundColor: "#ffffff",
                fontSize: "12px",
              }}
            >
              Cancel
            </button>
            <button
              type="button"
              onClick={() => void handleDeleteOrArchive(confirmDeleteJob)}
              style={{
                padding: "5px 12px",
                borderRadius: "6px",
                border: "none",
                backgroundColor: "var(--danger)",
                color: "#ffffff",
                fontSize: "12px",
                fontWeight: 600,
              }}
            >
              Confirm
            </button>
          </div>
        </div>
      )}

      {/* Top Action Bar */}
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "12px" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "14px", flexWrap: "wrap" }}>
          <span style={{ fontSize: "13px", color: "var(--text-secondary)" }}>
            {total} {total === 1 ? "job" : "jobs"} in shared pool
          </span>
          {profiles.length > 0 && (
            <label style={{ fontSize: "12px", color: "var(--text-secondary)", fontWeight: 500 }}>
              Tracking Profile:{" "}
              <select
                aria-label="Select tracking profile"
                value={selectedProfileId ?? ""}
                onChange={(e) => {
                  setApplicationsByJobId({});
                  setSelectedProfileId(Number(e.target.value));
                }}
                style={{
                  padding: "4px 8px",
                  borderRadius: "6px",
                  border: "1px solid var(--border-color)",
                  backgroundColor: "var(--bg-surface)",
                  fontSize: "12px",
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
          )}
        </div>
        <button
          type="button"
          onClick={() => {
            setSuccessMessage(null);
            setConfirmDeleteJob(null);
            setSelectedJob(null);
            setMode((prev) => (prev === "create" ? "list" : "create"));
          }}
          style={{
            padding: "7px 14px",
            borderRadius: "8px",
            border: "1px solid var(--accent)",
            backgroundColor: mode === "create" ? "var(--bg-surface)" : "var(--accent)",
            color: mode === "create" ? "var(--accent)" : "#ffffff",
            fontSize: "13px",
            fontWeight: 600,
          }}
        >
          {mode === "create" ? "Back to List" : "+ Add Job"}
        </button>
      </div>

      {/* Mode Views */}
      {mode === "create" && (
        <JobForm
          initialJob={null}
          submitting={submitting}
          onSave={handleSaveJob}
          onCancel={() => setMode("list")}
        />
      )}

      {mode === "edit" && selectedJob && (
        <JobForm
          initialJob={selectedJob}
          submitting={submitting}
          onSave={handleSaveJob}
          onCancel={() => setMode("list")}
        />
      )}

      {mode === "details" && selectedJob && (
        <JobDetailsPanel
          job={selectedJob}
          onClose={() => setMode("list")}
          onEdit={(job) => {
            setSelectedJob(job);
            setMode("edit");
          }}
          onRequestDelete={(job) => setConfirmDeleteJob(job)}
          profileId={selectedProfileId}
          application={applicationsByJobId[selectedJob.id] ?? null}
          onApplicationChanged={(updated) =>
            handleApplicationChanged(selectedJob.id, updated)
          }
        />
      )}

      {mode === "list" && (
        <>
          {/* Search, Filter & Sort Bar */}
          <form
            onSubmit={handleApplyFilters}
            style={{
              backgroundColor: "var(--bg-surface)",
              border: "1px solid var(--border-color)",
              borderRadius: "var(--radius)",
              padding: "14px",
              display: "flex",
              flexWrap: "wrap",
              gap: "8px",
              alignItems: "center",
            }}
          >
            <input
              placeholder="Search title, company, location, or description..."
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              style={{
                flex: "2 1 220px",
                padding: "7px 10px",
                borderRadius: "6px",
                border: "1px solid var(--border-color)",
                fontSize: "13px",
              }}
            />
            <input
              placeholder="Company..."
              value={companyInput}
              onChange={(e) => setCompanyInput(e.target.value)}
              style={{
                flex: "1 1 120px",
                padding: "7px 10px",
                borderRadius: "6px",
                border: "1px solid var(--border-color)",
                fontSize: "13px",
              }}
            />
            <input
              placeholder="Location..."
              value={locationInput}
              onChange={(e) => setLocationInput(e.target.value)}
              style={{
                flex: "1 1 120px",
                padding: "7px 10px",
                borderRadius: "6px",
                border: "1px solid var(--border-color)",
                fontSize: "13px",
              }}
            />
            <select
              value={remoteInput}
              onChange={(e) => setRemoteInput(e.target.value as WorkArrangement | "")}
              style={{
                padding: "7px 10px",
                borderRadius: "6px",
                border: "1px solid var(--border-color)",
                fontSize: "13px",
                backgroundColor: "#ffffff",
              }}
            >
              <option value="">All Arrangements</option>
              <option value="remote">Remote</option>
              <option value="hybrid">Hybrid</option>
              <option value="onsite">Onsite</option>
              <option value="unknown">Unknown</option>
            </select>
            <select
              value={employmentInput}
              onChange={(e) => setEmploymentInput(e.target.value as EmploymentType | "")}
              style={{
                padding: "7px 10px",
                borderRadius: "6px",
                border: "1px solid var(--border-color)",
                fontSize: "13px",
                backgroundColor: "#ffffff",
              }}
            >
              <option value="">All Types</option>
              <option value="full-time">Full-time</option>
              <option value="part-time">Part-time</option>
              <option value="contract">Contract</option>
              <option value="internship">Internship</option>
              <option value="other">Other</option>
              <option value="unknown">Unknown</option>
            </select>
            <select
              value={statusInput}
              onChange={(e) => setStatusInput(e.target.value as JobStatus | "")}
              style={{
                padding: "7px 10px",
                borderRadius: "6px",
                border: "1px solid var(--border-color)",
                fontSize: "13px",
                backgroundColor: "#ffffff",
              }}
            >
              <option value="">All Statuses</option>
              <option value="active">Active</option>
              <option value="expired">Expired</option>
              <option value="archived">Archived</option>
            </select>
            <select
              aria-label="Sort jobs"
              value={sortBy}
              onChange={(e) => {
                setOffset(0);
                setSortBy(e.target.value as JobSortOption);
              }}
              style={{
                padding: "7px 10px",
                borderRadius: "6px",
                border: "1px solid var(--border-color)",
                fontSize: "13px",
                backgroundColor: "#ffffff",
              }}
            >
              <option value="newest">Sort: Newest First</option>
              <option value="oldest">Sort: Oldest First</option>
              <option value="recently_updated">Sort: Recently Updated</option>
              <option value="title_asc">Sort: Title (A–Z)</option>
              <option value="company_asc">Sort: Company (A–Z)</option>
            </select>
            <button
              type="submit"
              style={{
                padding: "7px 14px",
                borderRadius: "6px",
                border: "none",
                backgroundColor: "var(--accent)",
                color: "#ffffff",
                fontSize: "13px",
                fontWeight: 600,
              }}
            >
              Search
            </button>
            <button
              type="button"
              onClick={handleResetFilters}
              style={{
                padding: "7px 12px",
                borderRadius: "6px",
                border: "1px solid var(--border-color)",
                backgroundColor: "#f8fafc",
                fontSize: "13px",
              }}
            >
              Clear
            </button>
          </form>

          {/* Table / States */}
          {loading ? (
            <div style={{ fontSize: "14px", color: "var(--text-secondary)" }}>
              Loading jobs...
            </div>
          ) : jobs.length === 0 ? (
            <div
              style={{
                backgroundColor: "var(--bg-surface)",
                border: "1px solid var(--border-color)",
                borderRadius: "var(--radius)",
                padding: "32px",
                textAlign: "center",
                color: "var(--text-secondary)",
                fontSize: "14px",
              }}
            >
              {hasActiveFilters ? (
                <>
                  No jobs match your current search or filters.{" "}
                  <button
                    type="button"
                    onClick={handleResetFilters}
                    style={{
                      border: "none",
                      background: "transparent",
                      color: "var(--accent)",
                      fontWeight: 600,
                      textDecoration: "underline",
                    }}
                  >
                    Clear filters
                  </button>
                </>
              ) : (
                <>
                  No jobs stored yet. Click <strong>+ Add Job</strong> to add your first job listing.
                </>
              )}
            </div>
          ) : (
            <div
              style={{
                backgroundColor: "var(--bg-surface)",
                border: "1px solid var(--border-color)",
                borderRadius: "var(--radius)",
                overflowX: "auto",
              }}
            >
              <table style={{ width: "100%", borderCollapse: "collapse", textAlign: "left" }}>
                <thead>
                  <tr style={{ borderBottom: "1px solid var(--border-color)", backgroundColor: "#f8fafc" }}>
                    <th style={{ padding: "12px 14px", fontSize: "12px", color: "var(--text-secondary)" }}>Title</th>
                    <th style={{ padding: "12px 14px", fontSize: "12px", color: "var(--text-secondary)" }}>Company</th>
                    <th style={{ padding: "12px 14px", fontSize: "12px", color: "var(--text-secondary)" }}>Location</th>
                    <th style={{ padding: "12px 14px", fontSize: "12px", color: "var(--text-secondary)" }}>Arrangement</th>
                    <th style={{ padding: "12px 14px", fontSize: "12px", color: "var(--text-secondary)" }}>Type</th>
                    <th style={{ padding: "12px 14px", fontSize: "12px", color: "var(--text-secondary)" }}>Status</th>
                    <th style={{ padding: "12px 14px", fontSize: "12px", color: "var(--text-secondary)" }}>Tracking</th>
                    <th style={{ padding: "12px 14px", fontSize: "12px", color: "var(--text-secondary)" }}>Posted</th>
                    <th style={{ padding: "12px 14px", fontSize: "12px", color: "var(--text-secondary)" }}>Added</th>
                    <th style={{ padding: "12px 14px", fontSize: "12px", color: "var(--text-secondary)" }}>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {jobs.map((job) => {
                    const badge = statusBadgeStyle(job.status);
                    return (
                      <tr key={job.id} style={{ borderBottom: "1px solid var(--border-color)" }}>
                        <td style={{ padding: "12px 14px", fontWeight: 600, fontSize: "14px" }}>
                          <button
                            type="button"
                            onClick={() => {
                              setSelectedJob(job);
                              setMode("details");
                            }}
                            style={{
                              border: "none",
                              background: "transparent",
                              color: "var(--accent)",
                              fontWeight: 600,
                              fontSize: "14px",
                              textAlign: "left",
                              padding: 0,
                            }}
                          >
                            {job.title}
                          </button>
                        </td>
                        <td style={{ padding: "12px 14px", fontSize: "13px", color: "var(--text-secondary)" }}>
                          {job.company}
                        </td>
                        <td style={{ padding: "12px 14px", fontSize: "13px", color: "var(--text-secondary)" }}>
                          {job.location || "—"}
                        </td>
                        <td style={{ padding: "12px 14px", fontSize: "13px", textTransform: "capitalize" }}>
                          {job.remote_type}
                        </td>
                        <td style={{ padding: "12px 14px", fontSize: "13px", textTransform: "capitalize" }}>
                          {job.employment_type}
                        </td>
                        <td style={{ padding: "12px 14px" }}>
                          <span
                            style={{
                              padding: "2px 9px",
                              borderRadius: "9999px",
                              fontSize: "11px",
                              fontWeight: 600,
                              textTransform: "capitalize",
                              backgroundColor: badge.bg,
                              color: badge.color,
                            }}
                          >
                            {job.status}
                          </span>
                        </td>
                        <td style={{ padding: "12px 14px" }}>
                          {applicationsByJobId[job.id] ? (
                            <StatusBadge status={applicationsByJobId[job.id].status} />
                          ) : (
                            <span style={{ fontSize: "12px", color: "var(--text-muted)" }}>
                              Untracked
                            </span>
                          )}
                        </td>
                        <td style={{ padding: "12px 14px", fontSize: "12px", color: "var(--text-muted)" }}>
                          {formatDate(job.posted_at)}
                        </td>
                        <td style={{ padding: "12px 14px", fontSize: "12px", color: "var(--text-muted)" }}>
                          {formatDate(job.ingested_at)}
                        </td>
                        <td style={{ padding: "12px 14px" }}>
                          <div style={{ display: "flex", gap: "8px" }}>
                            <button
                              type="button"
                              onClick={() => {
                                setSelectedJob(job);
                                setMode("edit");
                              }}
                              style={{
                                border: "1px solid var(--border-color)",
                                backgroundColor: "var(--bg-surface)",
                                borderRadius: "6px",
                                padding: "3px 8px",
                                fontSize: "12px",
                              }}
                            >
                              Edit
                            </button>
                            <button
                              type="button"
                              onClick={() => setConfirmDeleteJob(job)}
                              style={{
                                border: "1px solid var(--border-color)",
                                backgroundColor: "transparent",
                                color: "var(--danger)",
                                borderRadius: "6px",
                                padding: "3px 8px",
                                fontSize: "12px",
                              }}
                            >
                              Delete
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}

          {/* Pagination */}
          {total > PAGE_SIZE && (
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: "13px", color: "var(--text-secondary)" }}>
              <span>
                Showing {offset + 1}–{Math.min(offset + PAGE_SIZE, total)} of {total}
              </span>
              <div style={{ display: "flex", gap: "8px" }}>
                <button
                  type="button"
                  disabled={offset === 0}
                  onClick={() => setOffset((o) => Math.max(0, o - PAGE_SIZE))}
                  style={{
                    padding: "6px 12px",
                    borderRadius: "6px",
                    border: "1px solid var(--border-color)",
                    backgroundColor: "var(--bg-surface)",
                    opacity: offset === 0 ? 0.5 : 1,
                  }}
                >
                  Previous
                </button>
                <button
                  type="button"
                  disabled={offset + PAGE_SIZE >= total}
                  onClick={() => setOffset((o) => o + PAGE_SIZE)}
                  style={{
                    padding: "6px 12px",
                    borderRadius: "6px",
                    border: "1px solid var(--border-color)",
                    backgroundColor: "var(--bg-surface)",
                    opacity: offset + PAGE_SIZE >= total ? 0.5 : 1,
                  }}
                >
                  Next
                </button>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
