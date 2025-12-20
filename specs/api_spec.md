# ForgeRange V2 – Backend API Specification

This document defines the authoritative API contract for **ForgeRange V2**.
It is the single source of truth for frontend ↔ backend communication.

---

# 1. Authentication

## **POST /api/login**

Authenticate a user and set the `session` HttpOnly cookie.

### Body
```json
{
  "username": "string",
  "password": "string"
}
```

### Response
```json
{
  "access_token": "jwt",
  "token_type": "bearer"
}
```

---

## **GET /api/me**

Return the authenticated user's profile.

**Response:** `UserOut`

---

## **DELETE /api/logout**

Clear the `session` cookie.

---

# 2. Organizations

Base route: `/api/orgs`

### **GET /api/orgs** – list organizations
### **POST /api/orgs** – create organization
### **GET /api/orgs/{org_id}** – get organization
### **PUT /api/orgs/{org_id}** – update organization
### **DELETE /api/orgs/{org_id}** – delete organization

**Response type:** `OrgOut`

---

# 3. Teams

Base route: `/api/teams`

### **GET /api/teams** – list teams
### **POST /api/teams** – create team
### **GET /api/teams/{team_id}** – get team
### **PUT /api/teams/{team_id}** – update team
### **DELETE /api/teams/{team_id}** – delete team

### **POST /api/teams/{team_id}/logo** – upload team logo
```json
{
  "status": "ok",
  "logo_url": "/uploads/team-logos/{id}.png"
}
```

---

# 4. Team Roles

Base route: `/api/team-roles`

### **GET /api/team-roles** – list
### **POST /api/team-roles** – create
### **GET /api/team-roles/{role_id}** – get
### **PUT /api/team-roles/{role_id}** – update
### **DELETE /api/team-roles/{role_id}** – delete

**Response type:** `TeamRoleOut`

---

# 5. Team Members

Base route: `/api/teams/{team_id}/members`

### **GET /api/teams/{team_id}/members** – list
### **POST /api/teams/{team_id}/members** – add member
### **PUT /api/teams/{team_id}/members/{member_id}** – update role
### **DELETE /api/teams/{team_id}/members/{member_id}** – remove member

**Response type:** `TeamMemberOut`

---

# 6. Users

Base route: `/api/users`

### **GET /api/users** – list
### **POST /api/users** – create
### **GET /api/users/{user_id}** – get
### **PUT /api/users/{user_id}** – update
### **PUT /api/users/{user_id}/password** – reset password
### **DELETE /api/users/{user_id}** – delete

**Response type:** `UserOut`

---

# 7. Proxmox Nodes

Base route: `/api/proxmox`

### **GET /api/proxmox** – list
### **POST /api/proxmox** – create
### **GET /api/proxmox/{node_id}** – get
### **PUT /api/proxmox/{node_id}** – update
### **DELETE /api/proxmox/{node_id}** – delete

### **POST /api/proxmox/{node_id}/test** – test connectivity
```json
{
  "detail": "Connection OK",
  "status": "online"
}
```

**Response type:** `ProxmoxNodeOut`

---

# 8. Events

Base route: `/api/events`

### **GET /api/events** – list
### **POST /api/events** – create
### **GET /api/events/{event_id}** – get
### **PUT /api/events/{event_id}** – update
### **DELETE /api/events/{event_id}** – delete

**Response type:** `EventOut`

---

# 9. Targets (Universal Target Model – Hybrid)

Base route: `/api/targets`

Targets represent any resource that may be scanned, exploited, scored, or monitored, including:
VMs, containers, services, ICS/OT devices, sensors, actuators, flags, and grouped assets.

All core responses use **TargetOut**.

## 9.1 Core CRUD

### **GET /api/targets**
List all targets.

### **POST /api/targets**
Create a target.  
**Body:** `TargetCreate`  
**Response:** `TargetOut`

### **GET /api/targets/{target_id}**
Return full target details.

### **PUT /api/targets/{target_id}**
Update target.  
**Body:** `TargetUpdate`  
**Response:** `TargetOut`

### **DELETE /api/targets/{target_id}**
Delete a target.  
```json
{ "status": "ok" }
```

---

## 9.2 Industries (Critical Infrastructure)

### **GET /api/targets/{target_id}/industries**
Return industries assigned to target.

### **PUT /api/targets/{target_id}/industries**
Replace industries.  
```json
{ "industry_ids": ["uuid1", "uuid2"] }
```

**Response:** `TargetOut`

---

## 9.3 Services

### **GET /api/targets/{target_id}/services**
List services.

### **POST /api/targets/{target_id}/services**
Add/update a service mapping.
```json
{
  "service_id": "uuid",
  "port": 80,
  "metadata_json": { "banner": "nginx" }
}
```

### **DELETE /api/targets/{target_id}/services/{target_service_id}**
Remove a service mapping.

---

## 9.4 CVEs

### **GET /api/targets/{target_id}/cves**
List attached CVEs.

### **POST /api/targets/{target_id}/cves**
Attach a CVE.
```json
{
  "cve_id": "CVE-2025-12345",
  "notes": "optional"
}
```

### **DELETE /api/targets/{target_id}/cves/{target_cve_id}**
Detach CVE.

---

## 9.5 Scoring

### **GET /api/targets/{target_id}/scoring**
Retrieve scoring configuration.

### **PUT /api/targets/{target_id}/scoring**
Create/update scoring.  
```json
{
  "enabled": true,
  "base_points": 150,
  "first_blood_bonus": 50,
  "flag_regex": "^FLAG{.+}$"
}
```

---

## 9.6 MITRE ATT&CK Mapping

### **GET /api/targets/{target_id}/mitre**
List MITRE mappings.

### **PUT /api/targets/{target_id}/mitre**
Replace mapping set.  
```json
{
  "mappings": [
    {
      "tactic_id": "TA0001",
      "technique_id": "T1059",
      "subtechnique_id": "001"
    }
  ]
}
```

---

## 9.7 Proxmox Target Metadata

### **GET /api/targets/{target_id}/proxmox**
Return VM/CT metadata.  
**Response:** `ProxmoxMetadataOut`

### **POST /api/targets/{target_id}/proxmox/refresh**
Refresh guest-agent info.

---

## 9.8 ICS / OT Metadata

### **GET /api/targets/{target_id}/ics**
Return ICS metadata.

### **PUT /api/targets/{target_id}/ics**
Replace ICS metadata.
```json
{
  "ics_type": "plc",
  "address": "192.168.100.20",
  "unit_id": 1,
  "register": 40001
}
```

---

# 10. Anchors

Base route: `/api/anchors`

### GET /api/anchors – list  
### POST /api/anchors – create  
### GET /api/anchors/{anchor_id} – get  
### PUT /api/anchors/{anchor_id} – update  
### DELETE /api/anchors/{anchor_id} – delete  

Response: `AnchorOut`

---

# 11. Response Models

All endpoints return Pydantic models from:
```
/app/schemas/*
```

---

# 12. Authentication Notes

- All endpoints except `/api/login` require authentication.
- Admin-only endpoints use `get_current_admin`.

---

# This specification is the canonical reference for ForgeRange V2.
