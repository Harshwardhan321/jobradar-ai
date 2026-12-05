import {
  Application,
  ApplicationCreate,
  ApplicationListParams,
  ApplicationListResponse,
  ApplicationUpdate,
  BatchMatchRequest,
  BatchMatchResponse,
  CareerProfile,
  CareerProfileCreate,
  CareerProfileUpdate,
  HealthStatus,
  Job,
  JobCreate,
  JobDeleteResponse,
  JobListParams,
  JobListResponse,
  JobStats,
  JobUpdate,
  ProfileJobMatchResult,
  ProfileMatchListParams,
  ProfileMatchListResponse,
  ProfileReadiness,
  ProfileSkill,
  ProfileSkillCreate,
  ResumeUploadResponse,
} from "../types";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...init?.headers,
    },
    ...init,
  });

  if (!response.ok) {
    let message = `Request failed with status ${response.status}`;
    try {
      const errorBody = (await response.json()) as { detail?: string };
      if (errorBody.detail) {
        message = errorBody.detail;
      }
    } catch {
      // keep default status message
    }
    throw new Error(message);
  }

  return response.json() as Promise<T>;
}

export async function fetchHealth(): Promise<HealthStatus> {
  return requestJson<HealthStatus>("/health");
}

export async function fetchProfiles(): Promise<CareerProfile[]> {
  return requestJson<CareerProfile[]>("/api/v1/profiles");
}

export async function fetchActiveProfile(): Promise<CareerProfile | null> {
  const response = await fetch(`${API_BASE_URL}/api/v1/profiles/active`);
  if (response.status === 404) {
    return null;
  }
  if (!response.ok) {
    throw new Error(`Failed to fetch active profile (${response.status})`);
  }
  return response.json() as Promise<CareerProfile>;
}

export async function createProfile(
  payload: CareerProfileCreate
): Promise<CareerProfile> {
  return requestJson<CareerProfile>("/api/v1/profiles", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateProfile(
  profileId: number,
  payload: CareerProfileUpdate
): Promise<CareerProfile> {
  return requestJson<CareerProfile>(`/api/v1/profiles/${profileId}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function activateProfile(profileId: number): Promise<CareerProfile> {
  return requestJson<CareerProfile>(`/api/v1/profiles/${profileId}/activate`, {
    method: "PATCH",
  });
}

export async function deleteProfile(profileId: number): Promise<void> {
  const response = await fetch(`${API_BASE_URL}/api/v1/profiles/${profileId}`, {
    method: "DELETE",
  });
  if (!response.ok) {
    throw new Error(`Failed to delete profile (${response.status})`);
  }
}

export async function uploadProfileResume(
  profileId: number,
  file: File
): Promise<ResumeUploadResponse> {
  const formData = new FormData();
  formData.append("file", file);

  const response = await fetch(`${API_BASE_URL}/api/v1/profiles/${profileId}/resume`, {
    method: "POST",
    body: formData,
  });

  if (!response.ok) {
    let message = `Resume upload failed with status ${response.status}`;
    try {
      const errorBody = (await response.json()) as { detail?: string };
      if (errorBody.detail) {
        message = errorBody.detail;
      }
    } catch {
      // keep default message
    }
    throw new Error(message);
  }

  return response.json() as Promise<ResumeUploadResponse>;
}

export async function fetchProfileSkills(
  profileId: number
): Promise<ProfileSkill[]> {
  return requestJson<ProfileSkill[]>(`/api/v1/profiles/${profileId}/skills`);
}

export async function addProfileSkill(
  profileId: number,
  payload: ProfileSkillCreate
): Promise<ProfileSkill> {
  return requestJson<ProfileSkill>(`/api/v1/profiles/${profileId}/skills`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function removeProfileSkill(
  profileId: number,
  skillId: number
): Promise<void> {
  const response = await fetch(
    `${API_BASE_URL}/api/v1/profiles/${profileId}/skills/${skillId}`,
    { method: "DELETE" }
  );
  if (!response.ok) {
    throw new Error(`Failed to remove skill (${response.status})`);
  }
}

export async function fetchProfileReadiness(
  profileId: number
): Promise<ProfileReadiness> {
  return requestJson<ProfileReadiness>(
    `/api/v1/profiles/${profileId}/readiness`
  );
}

export async function fetchJobs(
  params: JobListParams = {}
): Promise<JobListResponse> {
  const query = new URLSearchParams();
  if (params.search) query.set("search", params.search);
  if (params.title) query.set("title", params.title);
  if (params.company) query.set("company", params.company);
  if (params.location) query.set("location", params.location);
  if (params.status) query.set("status", params.status);
  if (params.remote_type) query.set("remote_type", params.remote_type);
  if (params.employment_type) query.set("employment_type", params.employment_type);
  if (params.source_name) query.set("source_name", params.source_name);
  if (params.sort_by) query.set("sort_by", params.sort_by);
  if (params.limit !== undefined) query.set("limit", String(params.limit));
  if (params.offset !== undefined) query.set("offset", String(params.offset));

  const qs = query.toString();
  return requestJson<JobListResponse>(`/api/v1/jobs${qs ? `?${qs}` : ""}`);
}

export async function fetchJobStats(): Promise<JobStats> {
  return requestJson<JobStats>("/api/v1/jobs/stats");
}

export async function fetchJob(jobId: number): Promise<Job> {
  return requestJson<Job>(`/api/v1/jobs/${jobId}`);
}

export async function createJob(payload: JobCreate): Promise<Job> {
  return requestJson<Job>("/api/v1/jobs", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateJob(
  jobId: number,
  payload: JobUpdate
): Promise<Job> {
  return requestJson<Job>(`/api/v1/jobs/${jobId}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function deleteJob(jobId: number): Promise<JobDeleteResponse> {
  return requestJson<JobDeleteResponse>(`/api/v1/jobs/${jobId}`, {
    method: "DELETE",
  });
}

export async function fetchProfileMatches(
  profileId: number,
  params: ProfileMatchListParams = {}
): Promise<ProfileMatchListResponse> {
  const query = new URLSearchParams();
  if (params.only_current !== undefined) {
    query.set("only_current", String(params.only_current));
  }
  if (params.sort_by) query.set("sort_by", params.sort_by);
  if (params.limit !== undefined) query.set("limit", String(params.limit));
  if (params.offset !== undefined) query.set("offset", String(params.offset));

  const qs = query.toString();
  const safeProfileId = encodeURIComponent(String(profileId));
  return requestJson<ProfileMatchListResponse>(
    `/api/v1/profiles/${safeProfileId}/matches${qs ? `?${qs}` : ""}`
  );
}

export async function fetchProfileJobMatch(
  profileId: number,
  jobId: number
): Promise<ProfileJobMatchResult> {
  const safeProfileId = encodeURIComponent(String(profileId));
  const safeJobId = encodeURIComponent(String(jobId));
  return requestJson<ProfileJobMatchResult>(
    `/api/v1/profiles/${safeProfileId}/jobs/${safeJobId}/match`
  );
}

export async function evaluateProfileJobMatch(
  profileId: number,
  jobId: number
): Promise<ProfileJobMatchResult> {
  const safeProfileId = encodeURIComponent(String(profileId));
  const safeJobId = encodeURIComponent(String(jobId));
  return requestJson<ProfileJobMatchResult>(
    `/api/v1/profiles/${safeProfileId}/jobs/${safeJobId}/match`,
    { method: "POST" }
  );
}

export async function evaluateProfileMatchesBatch(
  profileId: number,
  payload: BatchMatchRequest = {}
): Promise<BatchMatchResponse> {
  const safeProfileId = encodeURIComponent(String(profileId));
  return requestJson<BatchMatchResponse>(
    `/api/v1/profiles/${safeProfileId}/matches/evaluate-batch`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export async function listApplications(
  profileId: number,
  params: ApplicationListParams = {}
): Promise<ApplicationListResponse> {
  const query = new URLSearchParams();
  if (params.status) query.set("status", params.status);
  if (params.limit !== undefined) query.set("limit", String(params.limit));
  if (params.offset !== undefined) query.set("offset", String(params.offset));

  const qs = query.toString();
  const safeProfileId = encodeURIComponent(String(profileId));
  return requestJson<ApplicationListResponse>(
    `/api/v1/profiles/${safeProfileId}/applications${qs ? `?${qs}` : ""}`
  );
}

export async function getApplication(
  profileId: number,
  applicationId: number
): Promise<Application> {
  const safeProfileId = encodeURIComponent(String(profileId));
  const safeAppId = encodeURIComponent(String(applicationId));
  return requestJson<Application>(
    `/api/v1/profiles/${safeProfileId}/applications/${safeAppId}`
  );
}

export async function createApplication(
  profileId: number,
  payload: ApplicationCreate
): Promise<Application> {
  const safeProfileId = encodeURIComponent(String(profileId));
  return requestJson<Application>(
    `/api/v1/profiles/${safeProfileId}/applications`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export async function updateApplication(
  profileId: number,
  applicationId: number,
  payload: ApplicationUpdate
): Promise<Application> {
  const safeProfileId = encodeURIComponent(String(profileId));
  const safeAppId = encodeURIComponent(String(applicationId));
  return requestJson<Application>(
    `/api/v1/profiles/${safeProfileId}/applications/${safeAppId}`,
    {
      method: "PATCH",
      body: JSON.stringify(payload),
    }
  );
}

export async function deleteApplication(
  profileId: number,
  applicationId: number
): Promise<void> {
  const safeProfileId = encodeURIComponent(String(profileId));
  const safeAppId = encodeURIComponent(String(applicationId));
  const response = await fetch(
    `${API_BASE_URL}/api/v1/profiles/${safeProfileId}/applications/${safeAppId}`,
    { method: "DELETE" }
  );
  if (!response.ok) {
    let message = `Failed to delete application (${response.status})`;
    try {
      const errorBody = (await response.json()) as { detail?: string };
      if (errorBody.detail) {
        message = errorBody.detail;
      }
    } catch {
      // keep default message
    }
    throw new Error(message);
  }
}
