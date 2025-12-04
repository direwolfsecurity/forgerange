# ForgeRange V2 – Backend API Specification

This document defines the authoritative API contract for **ForgeRange V2**. It is the single source of truth for frontend ↔ backend communication.

---

# 1. Authentication

## **POST /api/login**

Authenticate a user and set the `session` HttpOnly cookie.

**Body:**

```
{
  "username": "string",
  "password": "string"
}
```

**Response:**

```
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

Clears the `session` cookie.

---

# 2. Organizations

Base route: `/api/orgs`

### **GET /api/orgs** – list orgs

### **POST /api/orgs** – create org

### **GET /api/orgs/{org_id}** – get org

### **PUT /api/orgs/{org_id}** – update org

### **DELETE /api/orgs/{org_id}** – delete org

All responses use **OrgOut**.

---

# 3. Teams

Base route: `/api/teams`

### **GET /api/teams** – list teams

### **POST /api/teams** – create team

### **GET /api/teams/{team_id}** – get team

### **PUT /api/teams/{team_id}** – update team

### **DELETE /api/teams/{team_id}** – delete team

### **POST /api/teams/{team_id}/logo** – upload logo

Response:

```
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

All responses: **TeamRoleOut**.

---

# 5. Team Members

Base route: `/api/teams/{team_id}/members`

### **GET /api/teams/{team_id}/members** – list

### **POST /api/teams/{team_id}/members** – add member

### **PUT /api/teams/{team_id}/members/{member_id}** – update role

### **DELETE /api/teams/{team_id}/members/{member_id}** – remove member

All responses: **TeamMemberOut**.

---

# 6. Users

Base route: `/api/users`

### **GET /api/users** – list users

### **POST /api/users** – create user

### **GET /api/users/{user_id}** – get user

### **PUT /api/users/{user_id}** – update user

### **PUT /api/users/{user_id}/password** – reset password

### **DELETE /api/users/{user_id}** – delete user

Response type: **UserOut**.

---

# 7. Proxmox

Base route: `/api/proxmox`

### **GET /api/proxmox** – list nodes

### **POST /api/proxmox** – create node

### **GET /api/proxmox/{node_id}** – get node

### **PUT /api/proxmox/{node_id}** – update node

### **DELETE /api/proxmox/{node_id}** – delete node

### **POST /api/proxmox/{node_id}/test** – test connection

Response:

```
{
  "detail": "Connection OK",
  "status": "online"
}
```

All responses: **ProxmoxNodeOut**.

---

# 8. Events

Base route: `/api/events`

### **GET /api/events** – list events

### **POST /api/events** – create event

### **GET /api/events/{event_id}** – get event

### **PUT /api/events/{event_id}** – update

### **DELETE /api/events/{event_id}** – delete

Response: **EventOut**.

---

# 9. Targets

Base route: `/api/targets`

### **GET /api/targets** – list

### **POST /api/targets** – create

### **GET /api/targets/{target_id}** – get

### **PUT /api/targets/{target_id}** – update

### **DELETE /api/targets/{target_id}** – delete

Response: **TargetOut**.

---

# 10. Anchors

Base route: `/api/anchors`

### **GET /api/anchors** – list

### **POST /api/anchors** – create

### **GET /api/anchors/{anchor_id}** – get

### **PUT /api/anchors/{anchor_id}** – update

### **DELETE /api/anchors/{anchor_id}** – delete

Response: **AnchorOut**.

---

# 11. Response Models

Each endpoint returns the Pydantic output model defined in `/app/schemas/*`.

---

# 12. Authentication Notes

* All endpoints except `/api/login` require authentication.
* Admin-only endpoints use the `get_current_admin` dependency.

---

# This spec is the canonical reference.

Keep it updated when backend or frontend evolves.
