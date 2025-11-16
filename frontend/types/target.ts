// types/target.ts
export interface Target {
  id: string;
  event_id: string;
  hostname: string;
  ip: string;
  os: string;
  cvss: number;
  cve: string;
  category: string;
  created_at: string;
}

