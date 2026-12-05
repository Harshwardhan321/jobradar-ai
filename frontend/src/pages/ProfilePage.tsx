import { useCallback, useEffect, useRef, useState } from "react";
import {
  activateProfile,
  createProfile,
  deleteProfile,
  fetchProfiles,
  updateProfile,
  uploadProfileResume,
} from "../api/client";
import { ProfileEditorForm } from "../components/profile/ProfileEditorForm";
import { ProfileReadinessSection } from "../components/profile/ProfileReadinessSection";
import { ProfileSkillsSection } from "../components/profile/ProfileSkillsSection";
import { CareerProfile, CareerProfileCreate } from "../types";

const MAX_RESUME_BYTES = 5 * 1024 * 1024;

type EditorMode = "view" | "create" | "edit";

export function ProfilePage() {
  const [profiles, setProfiles] = useState<CareerProfile[]>([]);
  const [loading, setLoading] = useState(true);
  const [switchingId, setSwitchingId] = useState<number | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [mode, setMode] = useState<EditorMode>("view");
  const [confirmDeleteId, setConfirmDeleteId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);
  const [selectedResumeFile, setSelectedResumeFile] = useState<File | null>(null);
  const [uploadingResume, setUploadingResume] = useState(false);
  const [resumeExpanded, setResumeExpanded] = useState(false);
  const [readinessVersion, setReadinessVersion] = useState(0);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const loadProfiles = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchProfiles();
      setProfiles(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load profiles");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadProfiles();
  }, [loadProfiles]);

  const activeProfile =
    profiles.find((p) => p.is_active) ?? profiles[0] ?? null;

  const handleActivate = async (profileId: number) => {
    setSwitchingId(profileId);
    setError(null);
    setSuccessMessage(null);
    setConfirmDeleteId(null);
    setSelectedResumeFile(null);
    setResumeExpanded(false);
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
    try {
      const activated = await activateProfile(profileId);
      await loadProfiles();
      setMode("view");
      setSuccessMessage(`Switched active profile to "${activated.profile_name}".`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to activate profile");
    } finally {
      setSwitchingId(null);
    }
  };

  const handleResumeUpload = async () => {
    if (!activeProfile || !selectedResumeFile) return;

    if (selectedResumeFile.size > MAX_RESUME_BYTES) {
      setError("Selected file exceeds the 5 MB maximum size limit.");
      return;
    }

    setUploadingResume(true);
    setError(null);
    setSuccessMessage(null);
    try {
      const result = await uploadProfileResume(activeProfile.id, selectedResumeFile);
      setSelectedResumeFile(null);
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
      await loadProfiles();
      setResumeExpanded(true);
      setReadinessVersion((v) => v + 1);
      setSuccessMessage(
        `Extracted ${result.character_count.toLocaleString()} characters from "${result.filename}".`
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to upload resume");
    } finally {
      setUploadingResume(false);
    }
  };

  const handleSave = async (payload: CareerProfileCreate) => {
    setSubmitting(true);
    setError(null);
    setSuccessMessage(null);
    try {
      if (mode === "edit" && activeProfile) {
        const updated = await updateProfile(activeProfile.id, payload);
        setSuccessMessage(`Saved changes to "${updated.profile_name}".`);
      } else {
        const created = await createProfile(payload);
        setSuccessMessage(`Created profile "${created.profile_name}".`);
      }
      setMode("view");
      await loadProfiles();
      setReadinessVersion((v) => v + 1);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save profile");
    } finally {
      setSubmitting(false);
    }
  };

  const handleDelete = async (profile: CareerProfile) => {
    setError(null);
    setSuccessMessage(null);
    try {
      await deleteProfile(profile.id);
      setConfirmDeleteId(null);
      setMode("view");
      await loadProfiles();
      setSuccessMessage(`Deleted profile "${profile.profile_name}".`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete profile");
    }
  };

  if (loading) {
    return (
      <div style={{ fontSize: "14px", color: "var(--text-secondary)" }}>
        Loading career profiles...
      </div>
    );
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "16px", maxWidth: "820px" }}>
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
            onClick={() => void loadProfiles()}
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

      {/* Profile Switcher & Primary Action */}
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          flexWrap: "wrap",
          gap: "12px",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
          <span style={{ fontSize: "13px", color: "var(--text-secondary)", fontWeight: 500 }}>
            Career Profiles:
          </span>
          {profiles.map((profile) => {
            const isSelected = profile.is_active;
            const isBusy = switchingId === profile.id;
            return (
              <button
                key={profile.id}
                disabled={isBusy}
                onClick={() => void handleActivate(profile.id)}
                style={{
                  padding: "6px 12px",
                  borderRadius: "8px",
                  border: "1px solid var(--border-color)",
                  backgroundColor: isSelected ? "var(--accent)" : "var(--bg-surface)",
                  color: isSelected ? "#ffffff" : "var(--text-primary)",
                  fontSize: "13px",
                  fontWeight: 500,
                  opacity: isBusy ? 0.6 : 1,
                }}
              >
                {profile.profile_name}
                {isSelected ? " (Active)" : ""}
              </button>
            );
          })}
        </div>

        <button
          onClick={() => {
            setSuccessMessage(null);
            setConfirmDeleteId(null);
            setMode((prev) => (prev === "create" ? "view" : "create"));
          }}
          style={{
            padding: "6px 14px",
            borderRadius: "8px",
            border: "1px solid var(--accent)",
            backgroundColor: mode === "create" ? "var(--bg-surface)" : "var(--accent)",
            color: mode === "create" ? "var(--accent)" : "#ffffff",
            fontSize: "13px",
            fontWeight: 600,
          }}
        >
          {mode === "create" ? "Cancel" : "+ New Profile"}
        </button>
      </div>

      {/* Create or Edit Form */}
      {mode === "create" && (
        <ProfileEditorForm
          initialProfile={null}
          isFirstProfile={profiles.length === 0}
          submitting={submitting}
          onSave={handleSave}
          onCancel={() => setMode("view")}
        />
      )}

      {mode === "edit" && activeProfile && (
        <ProfileEditorForm
          initialProfile={activeProfile}
          isFirstProfile={false}
          submitting={submitting}
          onSave={handleSave}
          onCancel={() => setMode("view")}
        />
      )}

      {/* View Mode */}
      {mode === "view" && !activeProfile && (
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
          No career profiles found in the database. Click <strong>+ New Profile</strong> to create one.
        </div>
      )}

      {mode === "view" && activeProfile && (
        <div style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
          {/* Delete Confirmation Banner */}
          {confirmDeleteId === activeProfile.id && (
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
                Delete "{activeProfile.profile_name}"? This removes its profile-specific matches and applications, while keeping shared jobs intact.
              </span>
              <div style={{ display: "flex", gap: "8px" }}>
                <button
                  onClick={() => setConfirmDeleteId(null)}
                  style={{
                    padding: "5px 12px",
                    borderRadius: "6px",
                    border: "1px solid var(--border-color)",
                    backgroundColor: "#ffffff",
                    fontSize: "12px",
                    fontWeight: 500,
                  }}
                >
                  Cancel
                </button>
                <button
                  onClick={() => void handleDelete(activeProfile)}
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
                  Confirm Delete
                </button>
              </div>
            </div>
          )}

          {/* Basic & Career Overview Card */}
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
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "12px", flexWrap: "wrap" }}>
              <div>
                <div style={{ fontSize: "12px", color: "var(--accent)", fontWeight: 600 }}>
                  {activeProfile.profile_name}
                  {activeProfile.is_active ? " · Active Profile" : ""}
                </div>
                <h2 style={{ fontSize: "20px", fontWeight: 700 }}>{activeProfile.full_name}</h2>
                {activeProfile.headline && (
                  <p style={{ fontSize: "14px", color: "var(--text-secondary)" }}>
                    {activeProfile.headline}
                  </p>
                )}
                {activeProfile.email && (
                  <p style={{ fontSize: "13px", color: "var(--text-muted)" }}>
                    {activeProfile.email}
                  </p>
                )}
              </div>

              <div style={{ display: "flex", gap: "8px" }}>
                <button
                  onClick={() => {
                    setSuccessMessage(null);
                    setConfirmDeleteId(null);
                    setMode("edit");
                  }}
                  style={{
                    padding: "6px 12px",
                    borderRadius: "6px",
                    border: "1px solid var(--border-color)",
                    backgroundColor: "var(--bg-surface)",
                    color: "var(--text-primary)",
                    fontSize: "12px",
                    fontWeight: 600,
                  }}
                >
                  Edit Profile
                </button>
                <button
                  onClick={() => setConfirmDeleteId(activeProfile.id)}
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
                  Delete
                </button>
              </div>
            </div>

            {activeProfile.summary && (
              <p style={{ fontSize: "14px", color: "var(--text-secondary)" }}>
                {activeProfile.summary}
              </p>
            )}

            <div
              style={{
                display: "grid",
                gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))",
                gap: "16px",
                padding: "16px",
                backgroundColor: "#f8fafc",
                borderRadius: "8px",
              }}
            >
              <div>
                <div style={{ fontSize: "12px", color: "var(--text-muted)" }}>Locations</div>
                <div style={{ fontSize: "14px", fontWeight: 600 }}>
                  {activeProfile.preferred_locations.length > 0
                    ? activeProfile.preferred_locations.join(", ")
                    : "Not specified"}
                </div>
              </div>
              <div>
                <div style={{ fontSize: "12px", color: "var(--text-muted)" }}>Work Mode</div>
                <div style={{ fontSize: "14px", fontWeight: 600 }}>
                  {activeProfile.remote_preference || "Not specified"}
                </div>
              </div>
              <div>
                <div style={{ fontSize: "12px", color: "var(--text-muted)" }}>Experience</div>
                <div style={{ fontSize: "14px", fontWeight: 600 }}>
                  {activeProfile.years_of_experience !== null
                    ? `${activeProfile.years_of_experience} years`
                    : "Not specified"}
                </div>
              </div>
              <div>
                <div style={{ fontSize: "12px", color: "var(--text-muted)" }}>Min Compensation</div>
                <div style={{ fontSize: "14px", fontWeight: 600 }}>
                  {activeProfile.min_salary !== null
                    ? `$${activeProfile.min_salary.toLocaleString()}`
                    : "Not specified"}
                </div>
              </div>
            </div>

            <div>
              <h3 style={{ fontSize: "14px", fontWeight: 600, marginBottom: "8px" }}>Target Roles</h3>
              {activeProfile.target_roles.length === 0 ? (
                <p style={{ fontSize: "13px", color: "var(--text-muted)" }}>No target roles added.</p>
              ) : (
                <div style={{ display: "flex", flexWrap: "wrap", gap: "8px" }}>
                  {activeProfile.target_roles.map((role) => (
                    <span
                      key={role}
                      style={{
                        padding: "4px 10px",
                        borderRadius: "6px",
                        backgroundColor: "var(--accent-soft)",
                        color: "var(--accent)",
                        fontSize: "13px",
                        fontWeight: 500,
                      }}
                    >
                      {role}
                    </span>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* Readiness Card */}
          <ProfileReadinessSection
            profileId={activeProfile.id}
            refreshKey={readinessVersion}
          />

          {/* Skills Card */}
          <ProfileSkillsSection
            profileId={activeProfile.id}
            onSkillsChanged={() => setReadinessVersion((v) => v + 1)}
          />

          {/* Resume Card */}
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
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "8px" }}>
              <div>
                <h3 style={{ fontSize: "15px", fontWeight: 600 }}>Resume (PDF)</h3>
                <p style={{ fontSize: "12px", color: "var(--text-muted)" }}>
                  Accepted format: PDF only (max 5 MB). Text is extracted and stored on this profile.
                </p>
              </div>
              <span
                style={{
                  fontSize: "12px",
                  fontWeight: 600,
                  padding: "3px 10px",
                  borderRadius: "9999px",
                  backgroundColor: activeProfile.resume_text
                    ? "var(--success-soft)"
                    : "#f1f5f9",
                  color: activeProfile.resume_text
                    ? "var(--success)"
                    : "var(--text-secondary)",
                }}
              >
                {activeProfile.resume_text
                  ? `Extracted · ${activeProfile.resume_text.length.toLocaleString()} chars`
                  : "No resume uploaded"}
              </span>
            </div>

            <div style={{ display: "flex", alignItems: "center", flexWrap: "wrap", gap: "10px" }}>
              <input
                ref={fileInputRef}
                type="file"
                accept=".pdf,application/pdf"
                disabled={uploadingResume}
                onChange={(e) => setSelectedResumeFile(e.target.files?.[0] ?? null)}
                style={{ fontSize: "13px" }}
              />
              <button
                type="button"
                disabled={!selectedResumeFile || uploadingResume}
                onClick={() => void handleResumeUpload()}
                style={{
                  padding: "6px 14px",
                  borderRadius: "8px",
                  border: "none",
                  backgroundColor: "var(--accent)",
                  color: "#ffffff",
                  fontSize: "13px",
                  fontWeight: 600,
                  opacity: !selectedResumeFile || uploadingResume ? 0.6 : 1,
                }}
              >
                {uploadingResume
                  ? "Uploading & Extracting..."
                  : activeProfile.resume_text
                    ? "Replace Resume PDF"
                    : "Upload Resume PDF"}
              </button>
            </div>

            {activeProfile.resume_text && (
              <div>
                <button
                  type="button"
                  onClick={() => setResumeExpanded((prev) => !prev)}
                  style={{
                    border: "none",
                    background: "transparent",
                    color: "var(--accent)",
                    fontSize: "13px",
                    fontWeight: 600,
                    padding: 0,
                  }}
                >
                  {resumeExpanded ? "Hide Extracted Resume Text" : "Show Extracted Resume Text"}
                </button>
                {resumeExpanded && (
                  <pre
                    style={{
                      marginTop: "10px",
                      padding: "14px",
                      borderRadius: "8px",
                      backgroundColor: "#f8fafc",
                      border: "1px solid var(--border-color)",
                      fontSize: "12px",
                      lineHeight: 1.5,
                      color: "var(--text-secondary)",
                      whiteSpace: "pre-wrap",
                      maxHeight: "320px",
                      overflowY: "auto",
                      fontFamily: "ui-monospace, SFMono-Regular, Menlo, monospace",
                    }}
                  >
                    {activeProfile.resume_text}
                  </pre>
                )}
              </div>
            )}
          </div>

          {/* Education Card */}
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
            <h3 style={{ fontSize: "15px", fontWeight: 600 }}>Education</h3>
            {activeProfile.education.length === 0 ? (
              <p style={{ fontSize: "13px", color: "var(--text-muted)" }}>
                No education records added.
              </p>
            ) : (
              activeProfile.education.map((edu, index) => (
                <div
                  key={index}
                  style={{
                    paddingBottom: index < activeProfile.education.length - 1 ? "12px" : 0,
                    borderBottom:
                      index < activeProfile.education.length - 1
                        ? "1px solid var(--border-color)"
                        : "none",
                  }}
                >
                  <div style={{ fontWeight: 600, fontSize: "14px" }}>
                    {edu.degree}
                    {edu.field_of_study ? ` in ${edu.field_of_study}` : ""}
                  </div>
                  <div style={{ fontSize: "13px", color: "var(--text-secondary)" }}>
                    {edu.institution}
                    {edu.graduation_year ? ` · Class of ${edu.graduation_year}` : ""}
                  </div>
                </div>
              ))
            )}
          </div>

          {/* Work Experience Card */}
          <div
            style={{
              backgroundColor: "var(--bg-surface)",
              border: "1px solid var(--border-color)",
              borderRadius: "var(--radius)",
              padding: "20px",
              display: "flex",
              flexDirection: "column",
              gap: "14px",
            }}
          >
            <h3 style={{ fontSize: "15px", fontWeight: 600 }}>Work Experience</h3>
            {activeProfile.work_experience.length === 0 ? (
              <p style={{ fontSize: "13px", color: "var(--text-muted)" }}>
                No work experience records added.
              </p>
            ) : (
              activeProfile.work_experience.map((exp, index) => (
                <div
                  key={index}
                  style={{
                    paddingBottom: index < activeProfile.work_experience.length - 1 ? "14px" : 0,
                    borderBottom:
                      index < activeProfile.work_experience.length - 1
                        ? "1px solid var(--border-color)"
                        : "none",
                  }}
                >
                  <div style={{ fontWeight: 600, fontSize: "14px" }}>{exp.job_title}</div>
                  <div style={{ fontSize: "13px", color: "var(--text-secondary)", marginBottom: "6px" }}>
                    {exp.company} · {exp.start_date} – {exp.is_current ? "Present" : exp.end_date || "N/A"}
                  </div>
                  {exp.description && (
                    <p style={{ fontSize: "13px", color: "var(--text-secondary)", marginBottom: "6px" }}>
                      {exp.description}
                    </p>
                  )}
                  {exp.responsibilities && exp.responsibilities.length > 0 && (
                    <ul style={{ paddingLeft: "18px", fontSize: "13px", color: "var(--text-secondary)" }}>
                      {exp.responsibilities.map((resp, rIndex) => (
                        <li key={rIndex}>{resp}</li>
                      ))}
                    </ul>
                  )}
                </div>
              ))
            )}
          </div>

          {/* Search Preferences Card */}
          <div
            style={{
              backgroundColor: "var(--bg-surface)",
              border: "1px solid var(--border-color)",
              borderRadius: "var(--radius)",
              padding: "20px",
              display: "flex",
              flexDirection: "column",
              gap: "10px",
            }}
          >
            <h3 style={{ fontSize: "15px", fontWeight: 600 }}>Search Preferences</h3>
            <div style={{ fontSize: "13px", color: "var(--text-secondary)" }}>
              <strong>Keywords:</strong>{" "}
              {activeProfile.search_preferences?.keywords?.length
                ? activeProfile.search_preferences.keywords.join(", ")
                : "None"}
            </div>
            <div style={{ fontSize: "13px", color: "var(--text-secondary)" }}>
              <strong>Job Types:</strong>{" "}
              {activeProfile.search_preferences?.job_types?.length
                ? activeProfile.search_preferences.job_types.join(", ")
                : "None"}
            </div>
            <div style={{ fontSize: "13px", color: "var(--text-secondary)" }}>
              <strong>Excluded Companies:</strong>{" "}
              {activeProfile.search_preferences?.excluded_companies?.length
                ? activeProfile.search_preferences.excluded_companies.join(", ")
                : "None"}
            </div>
            {activeProfile.search_preferences?.notes && (
              <div style={{ fontSize: "13px", color: "var(--text-secondary)" }}>
                <strong>Notes:</strong> {activeProfile.search_preferences.notes}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
