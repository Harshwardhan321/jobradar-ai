export type NavSection =
  | "overview"
  | "recommended"
  | "all-jobs"
  | "applications"
  | "profile"
  | "settings";

export type ApplicationStatus =
  | "saved"
  | "applied"
  | "interviewing"
  | "offer"
  | "rejected"
  | "withdrawn"
  | "archived";

export interface HealthStatus {
  status: string;
  database: string;
  environment: string;
}

export interface JobItem {
  id: number;
  title: string;
  company: string;
  location: string;
  remoteType: "Remote" | "Hybrid" | "Onsite";
  salaryRange: string;
  source: string;
  postedAt: string;
  matchScore: number;
  priorityRank: number;
  skills: string[];
  matchSummary: string;
}

export interface ApplicationItem {
  id: number;
  jobTitle: string;
  company: string;
  status: ApplicationStatus;
  appliedAt: string;
  notes: string;
}

export interface EducationRecord {
  degree: string;
  field_of_study: string;
  institution: string;
  graduation_year?: number | null;
}

export interface WorkExperienceRecord {
  job_title: string;
  company: string;
  start_date: string;
  end_date?: string | null;
  is_current: boolean;
  description?: string;
  responsibilities: string[];
}

export interface SearchPreferences {
  keywords?: string[];
  excluded_companies?: string[];
  job_types?: string[];
  notes?: string;
}

export interface CareerProfile {
  id: number;
  profile_name: string;
  is_active: boolean;
  full_name: string;
  email: string | null;
  headline: string | null;
  summary: string | null;
  resume_text: string | null;
  education: EducationRecord[];
  work_experience: WorkExperienceRecord[];
  years_of_experience: number | null;
  target_roles: string[];
  preferred_locations: string[];
  remote_preference: string | null;
  min_salary: number | null;
  search_preferences: SearchPreferences;
  created_at: string;
  updated_at: string;
}

export interface CareerProfileCreate {
  profile_name: string;
  full_name: string;
  email?: string | null;
  headline?: string | null;
  summary?: string | null;
  resume_text?: string | null;
  education?: EducationRecord[];
  work_experience?: WorkExperienceRecord[];
  years_of_experience?: number | null;
  target_roles?: string[];
  preferred_locations?: string[];
  remote_preference?: string | null;
  min_salary?: number | null;
  search_preferences?: SearchPreferences;
  is_active?: boolean;
}

export type CareerProfileUpdate = Partial<CareerProfileCreate>;

export interface ResumeUploadResponse {
  profile_id: number;
  status: string;
  filename: string;
  character_count: number;
  preview: string;
}

export interface ProfileSkill {
  skill_id: number;
  name: string;
  category: string | null;
  proficiency: string | null;
}

export interface ProfileSkillCreate {
  name: string;
  category: string;
  proficiency?: string | null;
}

export interface SectionScore {
  section: string;
  score: number;
  max_score: number;
  status: "complete" | "partial" | "missing";
}

export interface ProfileReadiness {
  profile_id: number;
  overall_score: number;
  readiness_label: string;
  section_scores: SectionScore[];
  missing_fields: string[];
  recommendations: string[];
  evaluated_at: string;
}

export type WorkArrangement = "remote" | "hybrid" | "onsite" | "unknown";
export type EmploymentType =
  | "full-time"
  | "part-time"
  | "contract"
  | "internship"
  | "other"
  | "unknown";
export type JobStatus = "active" | "expired" | "archived";

export interface Job {
  id: number;
  source_id: number | null;
  source_name: string | null;
  external_id: string | null;
  url: string | null;
  title: string;
  company: string;
  location: string | null;
  remote_type: WorkArrangement;
  employment_type: EmploymentType;
  experience_requirement: string | null;
  salary_min: number | null;
  salary_max: number | null;
  currency: string | null;
  description: string | null;
  status: JobStatus;
  posted_at: string | null;
  expires_at: string | null;
  ingested_at: string;
  updated_at: string;
}

export interface JobCreate {
  title: string;
  company: string;
  description?: string | null;
  location?: string | null;
  remote_type?: WorkArrangement;
  employment_type?: EmploymentType;
  experience_requirement?: string | null;
  salary_min?: number | null;
  salary_max?: number | null;
  currency?: string | null;
  url?: string | null;
  source_name?: string | null;
  external_id?: string | null;
  posted_at?: string | null;
  expires_at?: string | null;
  status?: JobStatus;
}

export type JobUpdate = Partial<JobCreate>;

export interface JobListResponse {
  items: Job[];
  total: number;
  limit: number;
  offset: number;
}

export interface JobDeleteResponse {
  id: number;
  action: "deleted" | "archived";
  status: string;
}

export type JobSortOption =
  | "newest"
  | "oldest"
  | "recently_updated"
  | "title_asc"
  | "company_asc";

export interface JobListParams {
  search?: string;
  title?: string;
  company?: string;
  location?: string;
  status?: JobStatus | "";
  remote_type?: WorkArrangement | "";
  employment_type?: EmploymentType | "";
  source_name?: string;
  sort_by?: JobSortOption;
  limit?: number;
  offset?: number;
}

export interface JobStats {
  total_jobs: number;
  active_jobs: number;
  expired_jobs: number;
  archived_jobs: number;
  remote_jobs: number;
  hybrid_jobs: number;
  onsite_jobs: number;
  unknown_arrangement_jobs: number;
  recent_jobs_7d: number;
  employment_type_breakdown: Record<string, number>;
}

export interface SkillMatchItem {
  skill_id: number | null;
  name: string;
}

export interface SkillMatchAnalysis {
  matched_required_skills: SkillMatchItem[];
  missing_required_skills: SkillMatchItem[];
  matched_preferred_skills: SkillMatchItem[];
  missing_preferred_skills: SkillMatchItem[];
  matched_mentioned_skills: SkillMatchItem[];
  unmatched_mentioned_skills: SkillMatchItem[];
  unresolved_job_skills: string[];
  unresolved_profile_skills: string[];
}

export interface RoleMatchAnalysis {
  profile_target_roles: string[];
  matched_target_roles: string[];
  unmatched_target_roles: string[];
  job_title: string;
  job_category: string | null;
  status: "aligned" | "partially_aligned" | "not_aligned" | "unknown";
  evidence: string[];
}

export interface ExperienceMatchAnalysis {
  profile_years: number | null;
  job_min_years: number | null;
  job_max_years: number | null;
  status: "meets_minimum" | "below_minimum" | "within_range" | "above_range" | "unknown";
  explanation: string;
}

export interface SeniorityMatchAnalysis {
  profile_years: number | null;
  job_seniority: string;
  status: "aligned" | "potentially_underqualified" | "potentially_overqualified" | "unknown";
  explanation: string;
}

export interface LocationMatchAnalysis {
  profile_preferred_locations: string[];
  profile_remote_preference: string | null;
  job_location: string | null;
  job_remote_type: string;
  status: "aligned" | "partially_aligned" | "not_aligned" | "unknown";
  explanation: string;
}

export interface EmploymentMatchAnalysis {
  profile_job_types: string[];
  job_employment_type: string;
  status: "aligned" | "not_aligned" | "unknown";
  explanation: string;
}

export interface EducationMatchAnalysis {
  profile_education_count: number;
  job_education_requirements: string[];
  status:
    | "meets_requirement"
    | "potentially_meets_requirement"
    | "does_not_meet_requirement"
    | "unknown";
  explanation: string;
}

export interface CertificationMatchAnalysis {
  matched_certifications: string[];
  missing_certifications: string[];
  unknown_certifications: string[];
  explanation: string;
}

export interface MatchDataQuality {
  missing_profile_inputs: string[];
  missing_job_inputs: string[];
  notes: string[];
}

export interface MatchEvidenceSummary {
  positive_findings: string[];
  gaps_and_mismatches: string[];
  unknowns: string[];
}

export type EligibilityConstraintState =
  | "satisfied"
  | "potentially_unmet"
  | "explicitly_unmet"
  | "unknown";

export type EligibilityStatus =
  | "likely_eligible"
  | "potential_concern"
  | "likely_ineligible"
  | "insufficient_information";

export type ConfidenceTier = "high" | "medium" | "low" | "insufficient";

export interface EligibilityCheck {
  constraint: string;
  state: EligibilityConstraintState;
  reason: string;
}

export interface EligibilityAssessment {
  status: EligibilityStatus;
  checks: EligibilityCheck[];
}

export interface ScoreBreakdown {
  match_score: number | null;
  component_scores: Record<string, number | null>;
  base_weights: Record<string, number>;
  normalized_weights: Record<string, number>;
  skill_resolution_rate: number | null;
  evidence_completeness: number;
  confidence_tier: ConfidenceTier;
  scoring_version: string;
  scored_at: string;
}

export type ActionState =
  | "active"
  | "saved"
  | "already_handled"
  | "closed"
  | "insufficient_evidence";

export interface RankingFactors {
  priority_score: number | null;
  action_state: ActionState;
  gate_reason: string | null;
  freshness_status: "known" | "unknown";
  posted_age_days: number | null;
  freshness_score: number | null;
  effective_freshness: number | null;
  base_priority: number | null;
  eligibility_multiplier: number | null;
  saved_bonus: number;
  ranking_version: string;
  ranked_at: string;
}

export interface JobSummary {
  company: string | null;
  url: string | null;
  posted_at: string | null;
  status: string;
  extraction_status: string;
}

export type MatchSortOption = "evaluated_at" | "priority" | "match";

export interface ProfileJobMatchResult {
  profile_id: number;
  job_id: number;
  evaluated_at: string;
  matching_version: string;
  is_current: boolean;
  job_summary: JobSummary | null;
  match_score: number | null;
  priority_score: number | null;
  priority_rank: number | null;
  score_breakdown: ScoreBreakdown | null;
  eligibility_assessment: EligibilityAssessment | null;
  ranking_factors: RankingFactors | null;
  positive_factors: string[];
  negative_factors: string[];
  unknown_factors: string[];
  skill_analysis: SkillMatchAnalysis;
  role_analysis: RoleMatchAnalysis;
  experience_analysis: ExperienceMatchAnalysis;
  seniority_analysis: SeniorityMatchAnalysis;
  location_analysis: LocationMatchAnalysis;
  employment_analysis: EmploymentMatchAnalysis;
  education_analysis: EducationMatchAnalysis;
  certification_analysis: CertificationMatchAnalysis;
  data_quality: MatchDataQuality;
  evidence_summary: MatchEvidenceSummary;
}

export interface ProfileMatchListParams {
  only_current?: boolean;
  sort_by?: MatchSortOption;
  limit?: number;
  offset?: number;
}

export interface ProfileMatchListResponse {
  items: ProfileJobMatchResult[];
  total: number;
  limit: number;
  offset: number;
}

export interface BatchMatchRequest {
  limit?: number;
  force?: boolean;
}

export interface BatchMatchResponse {
  processed_count: number;
  skipped_count: number;
  failed_count: number;
  results: ProfileJobMatchResult[];
}

export interface ApplicationJobSummary {
  title: string;
  company: string;
  location: string | null;
  remote_type: string;
  url: string | null;
  status: string;
}

export interface Application {
  id: number;
  profile_id: number;
  job_id: number;
  status: ApplicationStatus;
  notes: string | null;
  applied_at: string | null;
  created_at: string;
  updated_at: string;
  job_summary: ApplicationJobSummary | null;
}

export interface ApplicationCreate {
  job_id: number;
  status?: ApplicationStatus;
  notes?: string | null;
  applied_at?: string | null;
}

export interface ApplicationUpdate {
  status?: ApplicationStatus;
  notes?: string | null;
  applied_at?: string | null;
}

export interface ApplicationListParams {
  status?: ApplicationStatus;
  limit?: number;
  offset?: number;
}

export interface ApplicationListResponse {
  items: Application[];
  total: number;
  limit: number;
  offset: number;
}
