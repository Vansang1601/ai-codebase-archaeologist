export type ResearchEvidence = { path: string; line_start: number; line_end: number; content: string };

export type StructuredOutput = {
  project_summary: string;
  technologies: string[];
  features: string[];
  architecture: string;
  modules: string[];
  code_explanation: string;
  dependencies: string[];
  findings: string[];
  evidence: string[];
  insufficient_evidence: boolean;
  limitations: string;
};

export type Candidate = {
  id: string;
  repository: string;
  project_name: string;
  commit_sha: string;
  group: string;
  task_type?: string;
  instruction: string;
  input: { source_code: ResearchEvidence; description: ResearchEvidence };
  evidence: ResearchEvidence[];
  license: string;
  reviewed: boolean;
  answer: string;
  structured_output?: StructuredOutput;
};

export type DatasetStats = {
  total_examples: number;
  reviewed_examples: number;
  valid_citation_examples: number;
  unique_source_files: number;
  by_repository: Record<string, number>;
  by_task_type: Record<string, number>;
  licenses: Record<string, number>;
};

export type ResearchResult = {
  repository: string;
  project_name: string;
  commit_sha: string;
  description_files: string[];
  license_files: string[];
  candidates: Candidate[];
  stats?: DatasetStats;
  notice: string;
};

export type SplitPreviewResult = {
  splits: { train: Candidate[]; validation: Candidate[]; test: Candidate[] };
  stats: { total: DatasetStats; train: DatasetStats; validation: DatasetStats; test: DatasetStats };
};
