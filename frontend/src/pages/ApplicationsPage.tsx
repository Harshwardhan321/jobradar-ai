import { useCallback, useEffect, useRef, useState } from "react";
import { ExternalLink, RefreshCw } from "lucide-react";
import {
  deleteApplication,
  fetchProfiles,
  listApplications,
  updateApplication,
} from "../api/client";
import { StatusBadge } from "../components/common/StatusBadge";
import {
  Application,
  ApplicationStatus,
  CareerProfile,
} from "../types";

const PAGE_SIZE = 20;

const ALL_STATUSES: { value: ApplicationStatus; label: string }[] = [
  { value: "saved", label: "Saved" },
  { value: "applied", label: "Applied" },
  { value: "interviewing", label: "Interviewing" },
  { value: "offer", label: "Offer" },
  { value: "rejected", label: "Rejected" },
  { value: "withdrawn", label: "Withdrawn" },
  { value: "archived", label: "Archived" },
];

function formatDate(iso: string | null): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

export function ApplicationsPage() {
  const [profiles, setProfiles] = useState<CareerProfile[]>([]);
  const [selectedProfileId, setSelectedProfileId] = useState<number | null>(null);
  const [loadingProfiles, setLoadingProfiles] = useState(true);

  const [applications, setApplications] = useState<Application[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [statusFilter, setStatusFilter] = useState<ApplicationStatus | "all">("all");

  const [loadingApps, setLoadingApps] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [mutatingAppId, setMutatingAppId] = useState<number | null>(null);
  const [editingNotesId, setEditingNotesId] = useState<number | null>(null);
  const [notesDraft, setNotesDraft] = useState("");
  const [confirmDeleteId, setConfirmDeleteId] = useState<number | null>(null);

  const requestSeq = useRef(0);

  const loadProfiles = useCallback(async () => {
    setLoadingProfiles(true);
    setError(null);
    try {
      const data = await fetchProfiles();
      setProfiles(data);
      setSelectedProfileId((prev) => {
        if (prev !== null && data.some((p) => p.id === prev)) return prev;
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

  const loadApplications = useCallback(async () => {
    if (selectedProfileId === null) {
      setApplications([]);
      setTotal(0);
      return;
    }
    const seq = ++requestSeq.current;
    setLoadingApps(true);
    setError(null);
    try {
      const res = await listApplications(selectedProfileId, {
        status: statusFilter === "all" ? undefined : statusFilter,
        limit: PAGE_SIZE,
        offset,
      });
      if (seq !== requestSeq.current) return;
      setApplications(res.items);
      setTotal(res.total);
    } catch (err) {
      if (seq !== requestSeq.current) return;
      setError(err instanceof Error ? err.message : "Failed to load applications.");
    } finally {
      if (seq === requestSeq.current) {
        setLoadingApps(false);
      }
    }
  }, [selectedProfileId, statusFilter, offset]);

  useEffect(() => {
    void loadApplications();
  }, [loadApplications]);

  const handleProfileChange = (nextId: number) => {
    if (nextId === selectedProfileId) return;
    setApplications([]);
    setTotal(0);
    setOffset(0);
    setEditingNotesId(null);
    setConfirmDeleteId(null);
    setNotice(null);
    setSelectedProfileId(nextId);
  };

  const handleFilterChange = (nextStatus: ApplicationStatus | "all") => {
    setOffset(0);
    setEditingNotesId(null);
    setConfirmDeleteId(null);
    setStatusFilter(nextStatus);
  };

  const handleStatusChange = async (appId: number, nextStatus: ApplicationStatus) => {
    if (selectedProfileId === null || mutatingAppId !== null) return;
    setMutatingAppId(appId);
    setError(null);
    setNotice(null);
    try {
      const updated = await updateApplication(selectedProfileId, appId, {
        status: nextStatus,
      });
      setNotice(`Updated application status to "${updated.status}".`);
      await loadApplications();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update application status.");
    } finally {
      setMutatingAppId(null);
    }
  };

  const handleSaveNotes = async (appId: number) => {
    if (selectedProfileId === null || mutatingAppId !== null) return;
    setMutatingAppId(appId);
    setError(null);
    setNotice(null);
    const trimmed = notesDraft.trim();
    try {
      await updateApplication(selectedProfileId, appId, {
        notes: trimmed.length > 0 ? trimmed : null,
      });
      setEditingNotesId(null);
      setNotice(trimmed.length > 0 ? "Updated application notes." : "Cleared application notes.");
      await loadApplications();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update application notes.");
    } finally {
      setMutatingAppId(null);
    }
  };

  const handleDelete = async (appId: number) => {
    if (selectedProfileId === null || mutatingAppId !== null) return;
    setMutatingAppId(appId);
    setError(null);
    setNotice(null);
    try {
      await deleteApplication(selectedProfileId, appId);
      setConfirmDeleteId(null);
      setNotice("Deleted application and restored job to untracked priority ranking.");
      // If deleting the last item on a non-first page, step back one page
      if (applications.length === 1 && offset > 0) {
        setOffset(Math.max(0, offset - PAGE_SIZE));
      } else {
        await loadApplications();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete application.");
    } finally {
      setMutatingAppId(null);
    }
  };

  const currentPage = Math.floor(offset / PAGE_SIZE) + 1;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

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
          Create a career profile in <strong>My Profile</strong> to track saved jobs and
          application progress.
        </p>
      </div>
    );
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "20px", minWidth: 0 }}>
      {/* Header */}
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
        <div style={{ maxWidth: "600px" }}>
          <h2 style={{ fontSize: "20px", fontWeight: 700, marginBottom: "4px" }}>
            Applications
          </h2>
          <p style={{ fontSize: "13px", color: "var(--text-secondary)" }}>
            Tracks saved jobs and application progress for the selected career profile. Updating an
            application status automatically synchronizes priority ranking.
          </p>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: "10px", flexWrap: "wrap" }}>
          <span
            style={{
              fontSize: "12px",
              fontWeight: 700,
              padding: "4px 10px",
              borderRadius: "9999px",
              backgroundColor: "var(--accent-soft)",
              color: "var(--accent)",
            }}
          >
            {total} {statusFilter === "all" ? "Total" : `Matching (${statusFilter})`}
          </span>

          <label style={{ fontSize: "13px", color: "var(--text-secondary)", fontWeight: 500 }}>
            Profile:{" "}
            <select
              aria-label="Select career profile"
              value={selectedProfileId ?? ""}
              disabled={mutatingAppId !== null}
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
            disabled={loadingApps || mutatingAppId !== null}
            onClick={() => void loadApplications()}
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
        </div>
      </div>

      {/* Status Filters */}
      <div
        style={{
          backgroundColor: "var(--bg-surface)",
          border: "1px solid var(--border-color)",
          borderRadius: "var(--radius)",
          padding: "12px 16px",
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          gap: "12px",
          flexWrap: "wrap",
        }}
      >
        <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
          <button
            type="button"
            onClick={() => handleFilterChange("all")}
            style={{
              padding: "5px 12px",
              borderRadius: "9999px",
              border: "1px solid var(--border-color)",
              backgroundColor: statusFilter === "all" ? "var(--accent)" : "var(--bg-surface)",
              color: statusFilter === "all" ? "#ffffff" : "var(--text-secondary)",
              fontSize: "12px",
              fontWeight: 600,
            }}
          >
            All
          </button>
          {ALL_STATUSES.map((st) => (
            <button
              key={st.value}
              type="button"
              onClick={() => handleFilterChange(st.value)}
              style={{
                padding: "5px 12px",
                borderRadius: "9999px",
                border: "1px solid var(--border-color)",
                backgroundColor:
                  statusFilter === st.value ? "var(--accent)" : "var(--bg-surface)",
                color: statusFilter === st.value ? "#ffffff" : "var(--text-secondary)",
                fontSize: "12px",
                fontWeight: 600,
              }}
            >
              {st.label}
            </button>
          ))}
        </div>

        <span style={{ fontSize: "12px", color: "var(--text-muted)" }}>
          Showing {applications.length} of {total}
        </span>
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
            onClick={() => void loadApplications()}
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

      {notice && (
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
          {notice}
        </div>
      )}

      {/* Application List */}
      {loadingApps ? (
        <div style={{ fontSize: "14px", color: "var(--text-secondary)" }}>
          Loading applications...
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
          {statusFilter === "all" ? (
            <>
              <h3 style={{ fontSize: "16px", fontWeight: 600, marginBottom: "8px" }}>
                No Applications Tracked Yet
              </h3>
              <p style={{ fontSize: "13px", color: "var(--text-secondary)" }}>
                Applications saved or tracked for this career profile will appear here.
              </p>
            </>
          ) : (
            <>
              <h3 style={{ fontSize: "16px", fontWeight: 600, marginBottom: "8px" }}>
                No "{statusFilter}" Applications
              </h3>
              <p style={{ fontSize: "13px", color: "var(--text-secondary)", marginBottom: "14px" }}>
                No applications match the selected status filter for this profile.
              </p>
              <button
                type="button"
                onClick={() => handleFilterChange("all")}
                style={{
                  padding: "7px 14px",
                  borderRadius: "6px",
                  border: "1px solid var(--border-color)",
                  backgroundColor: "var(--bg-surface)",
                  fontSize: "13px",
                  fontWeight: 600,
                }}
              >
                Show All Applications
              </button>
            </>
          )}
        </div>
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: "12px" }}>
          {applications.map((app) => {
            const summary = app.job_summary;
            const isBusy = mutatingAppId === app.id;
            const isEditingNotes = editingNotesId === app.id;
            const isConfirmingDelete = confirmDeleteId === app.id;

            return (
              <div
                key={app.id}
                style={{
                  backgroundColor: "var(--bg-surface)",
                  border: "1px solid var(--border-color)",
                  borderRadius: "var(--radius)",
                  padding: "18px 20px",
                  display: "flex",
                  flexDirection: "column",
                  gap: "12px",
                }}
              >
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "flex-start",
                    gap: "16px",
                    flexWrap: "wrap",
                  }}
                >
                  <div style={{ flex: "1 1 360px", minWidth: 0 }}>
                    <div
                      style={{
                        display: "flex",
                        alignItems: "center",
                        gap: "8px",
                        flexWrap: "wrap",
                        marginBottom: "6px",
                      }}
                    >
                      <StatusBadge status={app.status} />
                      {summary?.status && summary.status !== "active" && (
                        <span
                          style={{
                            fontSize: "11px",
                            fontWeight: 600,
                            padding: "2px 8px",
                            borderRadius: "9999px",
                            backgroundColor: "var(--warning-soft)",
                            color: "var(--warning)",
                            textTransform: "capitalize",
                          }}
                        >
                          Job {summary.status}
                        </span>
                      )}
                    </div>

                    <h3 style={{ fontSize: "16px", fontWeight: 700, marginBottom: "4px" }}>
                      {summary?.title || `Job #${app.job_id}`}
                    </h3>

                    <div style={{ fontSize: "13px", color: "var(--text-secondary)", marginBottom: "6px" }}>
                      <strong>{summary?.company || "Company unspecified"}</strong>
                      {summary?.location ? ` · ${summary.location}` : ""}
                      {summary?.remote_type && summary.remote_type !== "unknown"
                        ? ` · ${summary.remote_type}`
                        : ""}
                    </div>

                    <div style={{ fontSize: "12px", color: "var(--text-muted)" }}>
                      Saved {formatDate(app.created_at)}
                      {app.applied_at ? ` · Applied ${formatDate(app.applied_at)}` : ""}
                      {` · Updated ${formatDate(app.updated_at)}`}
                    </div>
                  </div>

                  {/* Actions */}
                  <div
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: "8px",
                      flexWrap: "wrap",
                    }}
                  >
                    <select
                      aria-label={`Change status for ${summary?.title || app.job_id}`}
                      value={app.status}
                      disabled={isBusy || mutatingAppId !== null}
                      onChange={(e) =>
                        void handleStatusChange(app.id, e.target.value as ApplicationStatus)
                      }
                      style={{
                        padding: "6px 10px",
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

                    {summary?.url && (
                      <a
                        href={summary.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        style={{
                          display: "inline-flex",
                          alignItems: "center",
                          gap: "4px",
                          padding: "6px 10px",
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
                      disabled={isBusy}
                      onClick={() => {
                        setConfirmDeleteId(null);
                        setEditingNotesId(isEditingNotes ? null : app.id);
                        setNotesDraft(app.notes || "");
                      }}
                      style={{
                        padding: "6px 10px",
                        borderRadius: "6px",
                        border: "1px solid var(--border-color)",
                        backgroundColor: "var(--bg-surface)",
                        fontSize: "12px",
                        fontWeight: 600,
                      }}
                    >
                      {isEditingNotes ? "Close Notes" : "Edit Notes"}
                    </button>

                    {!isConfirmingDelete ? (
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => {
                          setEditingNotesId(null);
                          setConfirmDeleteId(app.id);
                        }}
                        style={{
                          padding: "6px 10px",
                          borderRadius: "6px",
                          border: "1px solid var(--border-color)",
                          backgroundColor: "transparent",
                          color: "var(--danger)",
                          fontSize: "12px",
                          fontWeight: 600,
                        }}
                      >
                        Delete
                      </button>
                    ) : (
                      <div style={{ display: "flex", gap: "6px", alignItems: "center" }}>
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() => void handleDelete(app.id)}
                          style={{
                            padding: "6px 10px",
                            borderRadius: "6px",
                            border: "none",
                            backgroundColor: "var(--danger)",
                            color: "#ffffff",
                            fontSize: "12px",
                            fontWeight: 600,
                          }}
                        >
                          {isBusy ? "Deleting..." : "Confirm Delete"}
                        </button>
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() => setConfirmDeleteId(null)}
                          style={{
                            padding: "6px 10px",
                            borderRadius: "6px",
                            border: "1px solid var(--border-color)",
                            backgroundColor: "var(--bg-surface)",
                            fontSize: "12px",
                            fontWeight: 500,
                          }}
                        >
                          Cancel
                        </button>
                      </div>
                    )}
                  </div>
                </div>

                {/* Notes Preview or Editor */}
                {isEditingNotes ? (
                  <div
                    style={{
                      paddingTop: "10px",
                      borderTop: "1px solid var(--border-color)",
                      display: "flex",
                      flexDirection: "column",
                      gap: "8px",
                    }}
                  >
                    <textarea
                      aria-label="Application notes"
                      rows={3}
                      value={notesDraft}
                      onChange={(e) => setNotesDraft(e.target.value)}
                      placeholder="Add notes about this application (leave empty to clear)..."
                      style={{
                        width: "100%",
                        padding: "10px",
                        borderRadius: "6px",
                        border: "1px solid var(--border-color)",
                        fontSize: "13px",
                        fontFamily: "inherit",
                        resize: "vertical",
                      }}
                    />
                    <div style={{ display: "flex", gap: "8px" }}>
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => void handleSaveNotes(app.id)}
                        style={{
                          padding: "6px 14px",
                          borderRadius: "6px",
                          border: "none",
                          backgroundColor: "var(--accent)",
                          color: "#ffffff",
                          fontSize: "12px",
                          fontWeight: 600,
                        }}
                      >
                        {isBusy ? "Saving..." : "Save Notes"}
                      </button>
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => setEditingNotesId(null)}
                        style={{
                          padding: "6px 12px",
                          borderRadius: "6px",
                          border: "1px solid var(--border-color)",
                          backgroundColor: "var(--bg-surface)",
                          fontSize: "12px",
                          fontWeight: 500,
                        }}
                      >
                        Cancel
                      </button>
                    </div>
                  </div>
                ) : (
                  app.notes && (
                    <div
                      style={{
                        padding: "10px 12px",
                        borderRadius: "6px",
                        backgroundColor: "#f8fafc",
                        fontSize: "13px",
                        color: "var(--text-secondary)",
                        whiteSpace: "pre-wrap",
                      }}
                    >
                      {app.notes}
                    </div>
                  )
                )}
              </div>
            );
          })}
        </div>
      )}

      {/* Pagination */}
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
            Showing {offset + 1}–{Math.min(offset + PAGE_SIZE, total)} of {total} applications
            (Page {currentPage} of {totalPages})
          </span>
          <div style={{ display: "flex", gap: "8px" }}>
            <button
              type="button"
              disabled={offset === 0 || loadingApps}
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
              disabled={offset + PAGE_SIZE >= total || loadingApps}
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
