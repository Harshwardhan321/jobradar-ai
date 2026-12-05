import { CSSProperties, FormEvent, useState } from "react";
import {
  EmploymentType,
  Job,
  JobCreate,
  JobStatus,
  WorkArrangement,
} from "../../types";

interface JobFormProps {
  initialJob: Job | null;
  submitting: boolean;
  onSave: (payload: JobCreate) => Promise<void>;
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

const gridStyle: CSSProperties = {
  display: "grid",
  gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))",
  gap: "12px",
};

function toDateInputValue(iso: string | null | undefined): string {
  if (!iso) return "";
  return iso.slice(0, 10);
}

function isValidHttpUrl(value: string): boolean {
  try {
    const parsed = new URL(value);
    return parsed.protocol === "http:" || parsed.protocol === "https:";
  } catch {
    return false;
  }
}

export function JobForm({
  initialJob,
  submitting,
  onSave,
  onCancel,
}: JobFormProps) {
  const [title, setTitle] = useState(initialJob?.title ?? "");
  const [company, setCompany] = useState(initialJob?.company ?? "");
  const [description, setDescription] = useState(initialJob?.description ?? "");
  const [location, setLocation] = useState(initialJob?.location ?? "");
  const [remoteType, setRemoteType] = useState<WorkArrangement>(
    initialJob?.remote_type ?? "unknown"
  );
  const [employmentType, setEmploymentType] = useState<EmploymentType>(
    initialJob?.employment_type ?? "unknown"
  );
  const [experienceRequirement, setExperienceRequirement] = useState(
    initialJob?.experience_requirement ?? ""
  );
  const [salaryMin, setSalaryMin] = useState(
    initialJob?.salary_min != null ? String(initialJob.salary_min) : ""
  );
  const [salaryMax, setSalaryMax] = useState(
    initialJob?.salary_max != null ? String(initialJob.salary_max) : ""
  );
  const [currency, setCurrency] = useState(initialJob?.currency ?? "USD");
  const [url, setUrl] = useState(initialJob?.url ?? "");
  const [sourceName, setSourceName] = useState(initialJob?.source_name ?? "manual");
  const [externalId, setExternalId] = useState(initialJob?.external_id ?? "");
  const [postedAt, setPostedAt] = useState(toDateInputValue(initialJob?.posted_at));
  const [expiresAt, setExpiresAt] = useState(toDateInputValue(initialJob?.expires_at));
  const [status, setStatus] = useState<JobStatus>(initialJob?.status ?? "active");
  const [validationError, setValidationError] = useState<string | null>(null);

  const validate = (): string | null => {
    if (!title.trim()) return "Job title is required.";
    if (!company.trim()) return "Company name is required.";
    if (!description.trim()) return "Job description is required.";
    if (url.trim() && !isValidHttpUrl(url.trim())) {
      return "Application URL must be a valid http:// or https:// URL.";
    }
    const minVal = salaryMin !== "" ? Number(salaryMin) : null;
    const maxVal = salaryMax !== "" ? Number(salaryMax) : null;
    if (minVal !== null && minVal < 0) return "Minimum salary cannot be negative.";
    if (maxVal !== null && maxVal < 0) return "Maximum salary cannot be negative.";
    if (minVal !== null && maxVal !== null && maxVal < minVal) {
      return "Maximum salary must be greater than or equal to minimum salary.";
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

    const payload: JobCreate = {
      title: title.trim(),
      company: company.trim(),
      description: description.trim(),
      location: location.trim() || null,
      remote_type: remoteType,
      employment_type: employmentType,
      experience_requirement: experienceRequirement.trim() || null,
      salary_min: salaryMin !== "" ? Number(salaryMin) : null,
      salary_max: salaryMax !== "" ? Number(salaryMax) : null,
      currency: currency.trim() || "USD",
      url: url.trim() || null,
      source_name: sourceName.trim() || "manual",
      external_id: externalId.trim() || null,
      posted_at: postedAt ? `${postedAt}T00:00:00Z` : null,
      expires_at: expiresAt ? `${expiresAt}T00:00:00Z` : null,
      status,
    };

    await onSave(payload);
  };

  return (
    <form
      onSubmit={(e) => void handleSubmit(e)}
      style={{
        backgroundColor: "var(--bg-surface)",
        border: "1px solid var(--border-color)",
        borderRadius: "var(--radius)",
        padding: "22px",
        display: "flex",
        flexDirection: "column",
        gap: "16px",
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <h2 style={{ fontSize: "16px", fontWeight: 600 }}>
          {initialJob ? `Edit Job: ${initialJob.title}` : "Add New Job"}
        </h2>
      </div>

      {validationError && (
        <div
          style={{
            padding: "10px 14px",
            borderRadius: "8px",
            backgroundColor: "var(--danger-soft)",
            color: "var(--danger)",
            fontSize: "13px",
          }}
        >
          {validationError}
        </div>
      )}

      {/* Required Fields */}
      <div style={gridStyle}>
        <div>
          <label style={labelStyle}>Job Title *</label>
          <input
            required
            style={inputStyle}
            placeholder="e.g. Senior Backend Engineer"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
          />
        </div>
        <div>
          <label style={labelStyle}>Company *</label>
          <input
            required
            style={inputStyle}
            placeholder="e.g. Acme Labs"
            value={company}
            onChange={(e) => setCompany(e.target.value)}
          />
        </div>
      </div>

      <div>
        <label style={labelStyle}>Job Description *</label>
        <textarea
          required
          rows={5}
          style={{ ...inputStyle, resize: "vertical" }}
          placeholder="Paste or summarize the role description, requirements, and responsibilities..."
          value={description}
          onChange={(e) => setDescription(e.target.value)}
        />
      </div>

      {/* Optional Details */}
      <div style={gridStyle}>
        <div>
          <label style={labelStyle}>Location (optional)</label>
          <input
            style={inputStyle}
            placeholder="e.g. San Francisco, CA"
            value={location}
            onChange={(e) => setLocation(e.target.value)}
          />
        </div>
        <div>
          <label style={labelStyle}>Work Arrangement</label>
          <select
            style={inputStyle}
            value={remoteType}
            onChange={(e) => setRemoteType(e.target.value as WorkArrangement)}
          >
            <option value="remote">Remote</option>
            <option value="hybrid">Hybrid</option>
            <option value="onsite">Onsite</option>
            <option value="unknown">Unknown</option>
          </select>
        </div>
        <div>
          <label style={labelStyle}>Employment Type</label>
          <select
            style={inputStyle}
            value={employmentType}
            onChange={(e) => setEmploymentType(e.target.value as EmploymentType)}
          >
            <option value="full-time">Full-time</option>
            <option value="part-time">Part-time</option>
            <option value="contract">Contract</option>
            <option value="internship">Internship</option>
            <option value="other">Other</option>
            <option value="unknown">Unknown</option>
          </select>
        </div>
        <div>
          <label style={labelStyle}>Experience Requirement (optional)</label>
          <input
            style={inputStyle}
            placeholder="e.g. 5+ years"
            value={experienceRequirement}
            onChange={(e) => setExperienceRequirement(e.target.value)}
          />
        </div>
        <div>
          <label style={labelStyle}>Min Salary (optional)</label>
          <input
            type="number"
            min={0}
            style={inputStyle}
            placeholder="e.g. 150000"
            value={salaryMin}
            onChange={(e) => setSalaryMin(e.target.value)}
          />
        </div>
        <div>
          <label style={labelStyle}>Max Salary (optional)</label>
          <input
            type="number"
            min={0}
            style={inputStyle}
            placeholder="e.g. 190000"
            value={salaryMax}
            onChange={(e) => setSalaryMax(e.target.value)}
          />
        </div>
        <div>
          <label style={labelStyle}>Currency (optional)</label>
          <input
            maxLength={10}
            style={inputStyle}
            placeholder="USD"
            value={currency}
            onChange={(e) => setCurrency(e.target.value)}
          />
        </div>
        <div>
          <label style={labelStyle}>Application URL (optional)</label>
          <input
            type="url"
            style={inputStyle}
            placeholder="https://..."
            value={url}
            onChange={(e) => setUrl(e.target.value)}
          />
        </div>
        <div>
          <label style={labelStyle}>Source Name (optional)</label>
          <input
            style={inputStyle}
            placeholder="manual, LinkedIn, Greenhouse..."
            value={sourceName}
            onChange={(e) => setSourceName(e.target.value)}
          />
        </div>
        <div>
          <label style={labelStyle}>External Job ID (optional)</label>
          <input
            style={inputStyle}
            placeholder="e.g. GH-12345"
            value={externalId}
            onChange={(e) => setExternalId(e.target.value)}
          />
        </div>
        <div>
          <label style={labelStyle}>Posted Date (optional)</label>
          <input
            type="date"
            style={inputStyle}
            value={postedAt}
            onChange={(e) => setPostedAt(e.target.value)}
          />
        </div>
        <div>
          <label style={labelStyle}>Expiry Date (optional)</label>
          <input
            type="date"
            style={inputStyle}
            value={expiresAt}
            onChange={(e) => setExpiresAt(e.target.value)}
          />
        </div>
        <div>
          <label style={labelStyle}>Status</label>
          <select
            style={inputStyle}
            value={status}
            onChange={(e) => setStatus(e.target.value as JobStatus)}
          >
            <option value="active">Active</option>
            <option value="expired">Expired</option>
            <option value="archived">Archived</option>
          </select>
        </div>
      </div>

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
            opacity: submitting ? 0.65 : 1,
          }}
        >
          {submitting
            ? "Saving..."
            : initialJob
              ? "Save Job Changes"
              : "Create Job"}
        </button>
      </div>
    </form>
  );
}
