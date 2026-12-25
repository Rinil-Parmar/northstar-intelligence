// Shared RBAC entitlement vocabulary: lines of business and control functions, the way a bank
// segments access. These values tag documents at ingestion and are also the roles users hold, so
// retrieval RBAC is a simple intersection. Kept in step with
// services/harbour-data/src/harbour_data/rbac.py (ALLOWED_ROLES must match exactly).
export const ENTITLEMENTS = [
  "Retail Banking",
  "Commercial Lending",
  "Wealth",
  "Treasury & Markets",
  "Finance",
  "Operations",
  "Risk",
  "Compliance",
  "Fraud & AML",
  "Internal Audit",
] as const;

export type Entitlement = (typeof ENTITLEMENTS)[number];
