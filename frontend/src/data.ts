export type WorkflowStage = { name: string; description: string };
export type Agent = { name: string; role: string };
export type Repository = { name: string; description: string };
export const statuses = [
  "Running",
  "Completed",
  "In review",
  "Queued",
  "Failed",
] as const;
export type Job = {
  id: string;
  title: string;
  repo: string;
  status: (typeof statuses)[number];
  step: number;
  age: string;
  tests: string;
  review: string;
};
export type DashboardSummary = {
  metrics: { label: string; value: string; trend: string; points: number[] }[];
  stages: { label: string; count: number; color: string }[];
  throughput: number[];
};
export const stages: WorkflowStage[] = [
  {
    name: "Requirements",
    description: "Capture scope and acceptance criteria.",
  },
  { name: "Planning", description: "Break the request into reviewable tasks." },
  {
    name: "Implementation",
    description: "Prepare a patch in an isolated workspace.",
  },
  { name: "Testing", description: "Run checks and capture evidence." },
  { name: "Review", description: "Inspect changes and security risks." },
  {
    name: "Approval",
    description: "Request human sign-off on the exact revision.",
  },
  {
    name: "Deployment",
    description: "Release only after separate deployment approval.",
  },
];
export const agents: Agent[] = [
  { name: "Planner", role: "Translate requirements into a scoped plan." },
  { name: "Developer", role: "Prepare isolated code changes." },
  { name: "Tester", role: "Verify behavior and report regressions." },
  { name: "Reviewer", role: "Evaluate patches and flag risks." },
];
export const repos: Repository[] = [
  { name: "factory-api", description: "Service endpoints and job state" },
  { name: "factory-ui", description: "Operations dashboard" },
  { name: "factory-core", description: "Workflow and scheduling logic" },
];
export const jobs: Job[] = [
  {
    id: "JOB-1284",
    title: "Add retry policy to task runner",
    repo: "factory-core",
    status: "Running",
    step: 2,
    age: "2m ago",
    tests: "Pending",
    review: "Awaiting implementation",
  },
  {
    id: "JOB-1283",
    title: "Refactor health check endpoints",
    repo: "factory-api",
    status: "In review",
    step: 4,
    age: "8m ago",
    tests: "24 passed",
    review: "Check timeout handling",
  },
  {
    id: "JOB-1282",
    title: "Update dashboard navigation",
    repo: "factory-ui",
    status: "Completed",
    step: 6,
    age: "14m ago",
    tests: "18 passed",
    review: "Approved in simulation",
  },
  {
    id: "JOB-1281",
    title: "Validate workflow schemas",
    repo: "factory-core",
    status: "Queued",
    step: 0,
    age: "21m ago",
    tests: "Pending",
    review: "Awaiting planning",
  },
  {
    id: "JOB-1280",
    title: "Fix pagination edge cases",
    repo: "factory-api",
    status: "Failed",
    step: 3,
    age: "35m ago",
    tests: "12 passed, 1 failed",
    review: "Blocked by failing test",
  },
  {
    id: "JOB-1279",
    title: "Improve keyboard focus states",
    repo: "factory-ui",
    status: "Completed",
    step: 6,
    age: "48m ago",
    tests: "9 passed",
    review: "Approved in simulation",
  },
];
export const summary: DashboardSummary = {
  metrics: [
    {
      label: "Total jobs",
      value: "128",
      trend: "+16%",
      points: [3, 6, 5, 9, 6, 8, 13, 11, 14, 12, 18, 17, 21],
    },
    {
      label: "Active jobs",
      value: "12",
      trend: "+3",
      points: [5, 6, 10, 8, 12, 8, 7, 12, 15, 12, 14, 13, 17],
    },
    {
      label: "Success rate",
      value: "94.6%",
      trend: "+2.4%",
      points: [3, 7, 6, 9, 8, 13, 11, 15, 13, 16, 15, 16, 19],
    },
    {
      label: "Avg. duration",
      value: "8m 24s",
      trend: "−12%",
      points: [18, 16, 19, 13, 15, 12, 14, 9, 11, 6, 8, 4, 5],
    },
  ],
  stages: [
    { label: "Planning", count: 2, color: "#66acf9" },
    { label: "Implementation", count: 5, color: "#9580ff" },
    { label: "Testing", count: 3, color: "#43d4b1" },
    { label: "Review", count: 2, color: "#f0b766" },
  ],
  throughput: [11, 17, 13, 21, 16, 23, 27],
};
