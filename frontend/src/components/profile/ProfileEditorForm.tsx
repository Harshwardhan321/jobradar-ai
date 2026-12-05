import { CSSProperties, FormEvent, useState } from "react";
import {
  CareerProfile,
  CareerProfileCreate,
  EducationRecord,
  WorkExperienceRecord,
} from "../../types";

interface ProfileEditorFormProps {
  initialProfile: CareerProfile | null;
  isFirstProfile: boolean;
  submitting: boolean;
  onSave: (payload: CareerProfileCreate) => Promise<void>;
  onCancel: () => void;
}

const inputStyle: CSSProperties = {
  width: "100%",
  padding: "8px 10px",
  borderRadius: "6px",
  border: "1px solid var(--border-color)",
  fontSize: "13px",
  backgroundColor: "#ffffff",
  color: "var(--text-primary)",
};

const labelStyle: CSSProperties = {
  display: "block",
  fontSize: "12px",
  fontWeight: 600,
  color: "var(--text-secondary)",
  marginBottom: "4px",
};

const sectionStyle: CSSProperties = {
  backgroundColor: "var(--bg-surface)",
  border: "1px solid var(--border-color)",
  borderRadius: "var(--radius)",
  padding: "20px",
  display: "flex",
  flexDirection: "column",
  gap: "14px",
};

const gridStyle: CSSProperties = {
  display: "grid",
  gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
  gap: "12px",
};

const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

function splitCsv(value: string): string[] {
  return value
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
}

export function ProfileEditorForm({
  initialProfile,
  isFirstProfile,
  submitting,
  onSave,
  onCancel,
}: ProfileEditorFormProps) {
  const [profileName, setProfileName] = useState(initialProfile?.profile_name ?? "");
  const [fullName, setFullName] = useState(initialProfile?.full_name ?? "");
  const [email, setEmail] = useState(initialProfile?.email ?? "");
  const [headline, setHeadline] = useState(initialProfile?.headline ?? "");
  const [summary, setSummary] = useState(initialProfile?.summary ?? "");

  const [yearsOfExperience, setYearsOfExperience] = useState(
    initialProfile?.years_of_experience != null
      ? String(initialProfile.years_of_experience)
      : ""
  );
  const [remotePreference, setRemotePreference] = useState(
    initialProfile?.remote_preference ?? "Remote / Hybrid"
  );
  const [minSalary, setMinSalary] = useState(
    initialProfile?.min_salary != null ? String(initialProfile.min_salary) : ""
  );
  const [targetRolesText, setTargetRolesText] = useState(
    (initialProfile?.target_roles ?? []).join(", ")
  );
  const [locationsText, setLocationsText] = useState(
    (initialProfile?.preferred_locations ?? []).join(", ")
  );

  const [education, setEducation] = useState<EducationRecord[]>(
    initialProfile?.education ?? []
  );
  const [workExperience, setWorkExperience] = useState<WorkExperienceRecord[]>(
    initialProfile?.work_experience ?? []
  );

  const [keywordsText, setKeywordsText] = useState(
    (initialProfile?.search_preferences?.keywords ?? []).join(", ")
  );
  const [excludedCompaniesText, setExcludedCompaniesText] = useState(
    (initialProfile?.search_preferences?.excluded_companies ?? []).join(", ")
  );
  const [jobTypesText, setJobTypesText] = useState(
    (initialProfile?.search_preferences?.job_types ?? []).join(", ")
  );
  const [searchNotes, setSearchNotes] = useState(
    initialProfile?.search_preferences?.notes ?? ""
  );

  const [validationError, setValidationError] = useState<string | null>(null);

  const addEducation = () => {
    setEducation((prev) => [
      ...prev,
      { degree: "", field_of_study: "", institution: "", graduation_year: null },
    ]);
  };

  const updateEducation = (
    index: number,
    patch: Partial<EducationRecord>
  ) => {
    setEducation((prev) =>
      prev.map((item, i) => (i === index ? { ...item, ...patch } : item))
    );
  };

  const removeEducation = (index: number) => {
    setEducation((prev) => prev.filter((_, i) => i !== index));
  };

  const addExperience = () => {
    setWorkExperience((prev) => [
      ...prev,
      {
        job_title: "",
        company: "",
        start_date: "",
        end_date: "",
        is_current: false,
        description: "",
        responsibilities: [],
      },
    ]);
  };

  const updateExperience = (
    index: number,
    patch: Partial<WorkExperienceRecord>
  ) => {
    setWorkExperience((prev) =>
      prev.map((item, i) => (i === index ? { ...item, ...patch } : item))
    );
  };

  const removeExperience = (index: number) => {
    setWorkExperience((prev) => prev.filter((_, i) => i !== index));
  };

  const validate = (): string | null => {
    if (!profileName.trim()) return "Profile name is required.";
    if (!fullName.trim()) return "Full name is required.";
    if (email.trim() && !EMAIL_RE.test(email.trim())) {
      return "Please enter a valid email address.";
    }
    if (yearsOfExperience !== "" && Number(yearsOfExperience) < 0) {
      return "Years of experience cannot be negative.";
    }
    if (minSalary !== "" && Number(minSalary) < 0) {
      return "Minimum salary cannot be negative.";
    }
    for (let i = 0; i < education.length; i++) {
      const edu = education[i];
      if (!edu.degree.trim() || !edu.institution.trim()) {
        return `Education #${i + 1} requires both a degree and an institution.`;
      }
    }
    for (let i = 0; i < workExperience.length; i++) {
      const exp = workExperience[i];
      if (!exp.job_title.trim() || !exp.company.trim() || !exp.start_date.trim()) {
        return `Work Experience #${i + 1} requires job title, company, and start date.`;
      }
    }
    return null;
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const err = validate();
    if (err) {
      setValidationError(err);
      return;
    }
    setValidationError(null);

    const payload: CareerProfileCreate = {
      profile_name: profileName.trim(),
      full_name: fullName.trim(),
      email: email.trim() || null,
      headline: headline.trim() || null,
      summary: summary.trim() || null,
      years_of_experience:
        yearsOfExperience !== "" ? Number(yearsOfExperience) : null,
      remote_preference: remotePreference.trim() || null,
      min_salary: minSalary !== "" ? Number(minSalary) : null,
      target_roles: splitCsv(targetRolesText),
      preferred_locations: splitCsv(locationsText),
      education: education.map((edu) => ({
        degree: edu.degree.trim(),
        field_of_study: edu.field_of_study.trim(),
        institution: edu.institution.trim(),
        graduation_year: edu.graduation_year ?? null,
      })),
      work_experience: workExperience.map((exp) => ({
        job_title: exp.job_title.trim(),
        company: exp.company.trim(),
        start_date: exp.start_date.trim(),
        end_date: exp.is_current ? null : exp.end_date?.trim() || null,
        is_current: exp.is_current,
        description: exp.description?.trim() || "",
        responsibilities: exp.responsibilities.filter((r) => r.trim().length > 0),
      })),
      search_preferences: {
        keywords: splitCsv(keywordsText),
        excluded_companies: splitCsv(excludedCompaniesText),
        job_types: splitCsv(jobTypesText),
        notes: searchNotes.trim() || undefined,
      },
      is_active: initialProfile ? initialProfile.is_active : isFirstProfile,
    };

    await onSave(payload);
  };

  return (
    <form
      onSubmit={(e) => void handleSubmit(e)}
      style={{ display: "flex", flexDirection: "column", gap: "16px" }}
    >
      {validationError && (
        <div
          style={{
            padding: "12px 16px",
            borderRadius: "8px",
            backgroundColor: "var(--danger-soft)",
            color: "var(--danger)",
            fontSize: "13px",
            fontWeight: 500,
          }}
        >
          {validationError}
        </div>
      )}

      {/* Basic Information */}
      <section style={sectionStyle}>
        <h3 style={{ fontSize: "15px", fontWeight: 600 }}>Basic Information</h3>
        <div style={gridStyle}>
          <div>
            <label style={labelStyle}>Profile Name *</label>
            <input
              required
              style={inputStyle}
              placeholder="e.g. Backend & AI Systems"
              value={profileName}
              onChange={(e) => setProfileName(e.target.value)}
            />
          </div>
          <div>
            <label style={labelStyle}>Full Name *</label>
            <input
              required
              style={inputStyle}
              placeholder="Your full name"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
            />
          </div>
          <div>
            <label style={labelStyle}>Email (optional)</label>
            <input
              type="email"
              style={inputStyle}
              placeholder="you@example.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </div>
          <div>
            <label style={labelStyle}>Headline (optional)</label>
            <input
              style={inputStyle}
              placeholder="e.g. Senior Backend Engineer"
              value={headline}
              onChange={(e) => setHeadline(e.target.value)}
            />
          </div>
        </div>
        <div>
          <label style={labelStyle}>Summary (optional)</label>
          <textarea
            rows={3}
            style={{ ...inputStyle, resize: "vertical" }}
            placeholder="Brief career summary for this profile..."
            value={summary}
            onChange={(e) => setSummary(e.target.value)}
          />
        </div>
      </section>

      {/* Career Information */}
      <section style={sectionStyle}>
        <h3 style={{ fontSize: "15px", fontWeight: 600 }}>Career Information</h3>
        <div style={gridStyle}>
          <div>
            <label style={labelStyle}>Years of Experience (optional)</label>
            <input
              type="number"
              min={0}
              max={70}
              style={inputStyle}
              placeholder="e.g. 5"
              value={yearsOfExperience}
              onChange={(e) => setYearsOfExperience(e.target.value)}
            />
          </div>
          <div>
            <label style={labelStyle}>Remote Preference (optional)</label>
            <select
              style={inputStyle}
              value={remotePreference}
              onChange={(e) => setRemotePreference(e.target.value)}
            >
              <option value="Remote">Remote</option>
              <option value="Hybrid">Hybrid</option>
              <option value="Onsite">Onsite</option>
              <option value="Remote / Hybrid">Remote / Hybrid</option>
            </select>
          </div>
          <div>
            <label style={labelStyle}>Minimum Salary (USD, optional)</label>
            <input
              type="number"
              min={0}
              style={inputStyle}
              placeholder="e.g. 150000"
              value={minSalary}
              onChange={(e) => setMinSalary(e.target.value)}
            />
          </div>
          <div>
            <label style={labelStyle}>Target Job Titles (comma-separated)</label>
            <input
              style={inputStyle}
              placeholder="Senior Backend Engineer, AI Engineer"
              value={targetRolesText}
              onChange={(e) => setTargetRolesText(e.target.value)}
            />
          </div>
          <div>
            <label style={labelStyle}>Preferred Locations (comma-separated)</label>
            <input
              style={inputStyle}
              placeholder="San Francisco, Remote (US)"
              value={locationsText}
              onChange={(e) => setLocationsText(e.target.value)}
            />
          </div>
        </div>
      </section>

      {/* Education */}
      <section style={sectionStyle}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <h3 style={{ fontSize: "15px", fontWeight: 600 }}>Education</h3>
          <button
            type="button"
            onClick={addEducation}
            style={{
              padding: "5px 10px",
              borderRadius: "6px",
              border: "1px solid var(--border-color)",
              backgroundColor: "#f8fafc",
              fontSize: "12px",
              fontWeight: 600,
            }}
          >
            + Add Education
          </button>
        </div>

        {education.length === 0 ? (
          <p style={{ fontSize: "13px", color: "var(--text-muted)" }}>
            No education records added. Click "+ Add Education" to include one.
          </p>
        ) : (
          education.map((edu, index) => (
            <div
              key={index}
              style={{
                padding: "14px",
                borderRadius: "8px",
                backgroundColor: "#f8fafc",
                border: "1px solid var(--border-color)",
                display: "flex",
                flexDirection: "column",
                gap: "10px",
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <span style={{ fontSize: "12px", fontWeight: 600, color: "var(--text-secondary)" }}>
                  Education #{index + 1}
                </span>
                <button
                  type="button"
                  onClick={() => removeEducation(index)}
                  style={{
                    border: "none",
                    background: "transparent",
                    color: "var(--danger)",
                    fontSize: "12px",
                    fontWeight: 500,
                  }}
                >
                  Remove
                </button>
              </div>
              <div style={gridStyle}>
                <div>
                  <label style={labelStyle}>Degree *</label>
                  <input
                    style={inputStyle}
                    placeholder="e.g. B.S., M.S."
                    value={edu.degree}
                    onChange={(e) => updateEducation(index, { degree: e.target.value })}
                  />
                </div>
                <div>
                  <label style={labelStyle}>Field of Study (optional)</label>
                  <input
                    style={inputStyle}
                    placeholder="e.g. Computer Science"
                    value={edu.field_of_study}
                    onChange={(e) =>
                      updateEducation(index, { field_of_study: e.target.value })
                    }
                  />
                </div>
                <div>
                  <label style={labelStyle}>Institution *</label>
                  <input
                    style={inputStyle}
                    placeholder="University or college"
                    value={edu.institution}
                    onChange={(e) =>
                      updateEducation(index, { institution: e.target.value })
                    }
                  />
                </div>
                <div>
                  <label style={labelStyle}>Graduation Year (optional)</label>
                  <input
                    type="number"
                    min={1950}
                    max={2040}
                    style={inputStyle}
                    placeholder="e.g. 2021"
                    value={edu.graduation_year ?? ""}
                    onChange={(e) =>
                      updateEducation(index, {
                        graduation_year: e.target.value ? Number(e.target.value) : null,
                      })
                    }
                  />
                </div>
              </div>
            </div>
          ))
        )}
      </section>

      {/* Work Experience */}
      <section style={sectionStyle}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <h3 style={{ fontSize: "15px", fontWeight: 600 }}>Work Experience</h3>
          <button
            type="button"
            onClick={addExperience}
            style={{
              padding: "5px 10px",
              borderRadius: "6px",
              border: "1px solid var(--border-color)",
              backgroundColor: "#f8fafc",
              fontSize: "12px",
              fontWeight: 600,
            }}
          >
            + Add Experience
          </button>
        </div>

        {workExperience.length === 0 ? (
          <p style={{ fontSize: "13px", color: "var(--text-muted)" }}>
            No work experience records added. Click "+ Add Experience" to include one.
          </p>
        ) : (
          workExperience.map((exp, index) => (
            <div
              key={index}
              style={{
                padding: "14px",
                borderRadius: "8px",
                backgroundColor: "#f8fafc",
                border: "1px solid var(--border-color)",
                display: "flex",
                flexDirection: "column",
                gap: "10px",
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <span style={{ fontSize: "12px", fontWeight: 600, color: "var(--text-secondary)" }}>
                  Experience #{index + 1}
                </span>
                <button
                  type="button"
                  onClick={() => removeExperience(index)}
                  style={{
                    border: "none",
                    background: "transparent",
                    color: "var(--danger)",
                    fontSize: "12px",
                    fontWeight: 500,
                  }}
                >
                  Remove
                </button>
              </div>
              <div style={gridStyle}>
                <div>
                  <label style={labelStyle}>Job Title *</label>
                  <input
                    style={inputStyle}
                    placeholder="e.g. Senior Backend Engineer"
                    value={exp.job_title}
                    onChange={(e) =>
                      updateExperience(index, { job_title: e.target.value })
                    }
                  />
                </div>
                <div>
                  <label style={labelStyle}>Company *</label>
                  <input
                    style={inputStyle}
                    placeholder="Company name"
                    value={exp.company}
                    onChange={(e) =>
                      updateExperience(index, { company: e.target.value })
                    }
                  />
                </div>
                <div>
                  <label style={labelStyle}>Start Date *</label>
                  <input
                    style={inputStyle}
                    placeholder="e.g. 2022-03"
                    value={exp.start_date}
                    onChange={(e) =>
                      updateExperience(index, { start_date: e.target.value })
                    }
                  />
                </div>
                <div>
                  <label style={labelStyle}>End Date (optional)</label>
                  <input
                    disabled={exp.is_current}
                    style={{
                      ...inputStyle,
                      backgroundColor: exp.is_current ? "#e2e8f0" : "#ffffff",
                    }}
                    placeholder={exp.is_current ? "Present" : "e.g. 2025-01"}
                    value={exp.is_current ? "" : exp.end_date ?? ""}
                    onChange={(e) =>
                      updateExperience(index, { end_date: e.target.value })
                    }
                  />
                </div>
              </div>

              <label
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: "8px",
                  fontSize: "13px",
                  color: "var(--text-secondary)",
                }}
              >
                <input
                  type="checkbox"
                  checked={exp.is_current}
                  onChange={(e) =>
                    updateExperience(index, {
                      is_current: e.target.checked,
                      end_date: e.target.checked ? null : exp.end_date,
                    })
                  }
                />
                I currently work here
              </label>

              <div>
                <label style={labelStyle}>Job Description (optional)</label>
                <textarea
                  rows={2}
                  style={{ ...inputStyle, resize: "vertical" }}
                  placeholder="Role overview..."
                  value={exp.description ?? ""}
                  onChange={(e) =>
                    updateExperience(index, { description: e.target.value })
                  }
                />
              </div>

              <div>
                <label style={labelStyle}>
                  Key Responsibilities (one per line, optional)
                </label>
                <textarea
                  rows={3}
                  style={{ ...inputStyle, resize: "vertical" }}
                  placeholder={"Designed REST APIs\nLed database migrations"}
                  value={exp.responsibilities.join("\n")}
                  onChange={(e) =>
                    updateExperience(index, {
                      responsibilities: e.target.value.split("\n"),
                    })
                  }
                />
              </div>
            </div>
          ))
        )}
      </section>

      {/* Search Preferences */}
      <section style={sectionStyle}>
        <h3 style={{ fontSize: "15px", fontWeight: 600 }}>Search Preferences (optional)</h3>
        <div style={gridStyle}>
          <div>
            <label style={labelStyle}>Target Keywords (comma-separated)</label>
            <input
              style={inputStyle}
              placeholder="FastAPI, LLM, Distributed Systems"
              value={keywordsText}
              onChange={(e) => setKeywordsText(e.target.value)}
            />
          </div>
          <div>
            <label style={labelStyle}>Preferred Job Types (comma-separated)</label>
            <input
              style={inputStyle}
              placeholder="Full-time, Contract"
              value={jobTypesText}
              onChange={(e) => setJobTypesText(e.target.value)}
            />
          </div>
          <div>
            <label style={labelStyle}>Excluded Companies (comma-separated)</label>
            <input
              style={inputStyle}
              placeholder="Company A, Agency B"
              value={excludedCompaniesText}
              onChange={(e) => setExcludedCompaniesText(e.target.value)}
            />
          </div>
        </div>
        <div>
          <label style={labelStyle}>Additional Notes</label>
          <textarea
            rows={2}
            style={{ ...inputStyle, resize: "vertical" }}
            placeholder="Any extra search criteria or dealbreakers..."
            value={searchNotes}
            onChange={(e) => setSearchNotes(e.target.value)}
          />
        </div>
      </section>

      {/* Form Actions */}
      <div style={{ display: "flex", justifyContent: "flex-end", gap: "10px" }}>
        <button
          type="button"
          disabled={submitting}
          onClick={onCancel}
          style={{
            padding: "8px 16px",
            borderRadius: "8px",
            border: "1px solid var(--border-color)",
            backgroundColor: "var(--bg-surface)",
            color: "var(--text-primary)",
            fontSize: "13px",
            fontWeight: 500,
          }}
        >
          Cancel
        </button>
        <button
          type="submit"
          disabled={submitting}
          style={{
            padding: "8px 18px",
            borderRadius: "8px",
            border: "none",
            backgroundColor: "var(--accent)",
            color: "#ffffff",
            fontSize: "13px",
            fontWeight: 600,
            opacity: submitting ? 0.7 : 1,
          }}
        >
          {submitting
            ? "Saving..."
            : initialProfile
              ? "Save Changes"
              : "Create Profile"}
        </button>
      </div>
    </form>
  );
}
