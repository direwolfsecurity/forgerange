# 🛠️ ForgeRange  
**Cyber Range Management & Analytics Platform**  
*Phase 1 – Core Telemetry and Infrastructure*  

---

## 📚 Overview  
ForgeRange is a modular cyber-range management and analytics system designed to integrate **xAPI telemetry**, **learner analytics**, and **target automation**.  
The architecture merges traditional CTF-style scoring with training analytics, mapped to frameworks like **MITRE ATT&CK**, **Dreyfus**, and **Bloom**.

---

## 🧱 System Architecture  

| Node | Role | IP | Components |
|------|------|----|-------------|
| **DB Node** | Central Data Store | `192.168.100.200` | PostgreSQL 16 |
| **Analytics Node** | Telemetry & Visualization | `192.168.100.201` | Yet Analytics SQL LRS + Grafana |
| **Range Manager Node** | Application Layer | `192.168.100.202` | Apache 2 + FastAPI Backend + Next.js Frontend |

Each node runs **Ubuntu 24.04 Server** (8 vCPU / 16–24 GB RAM).

---

## ⚙️ Core Components  

### 🐍 Backend — FastAPI  
Handles API routes for users, events, teams, targets, and scoring.  
Integrates with PostgreSQL and the LRS for xAPI telemetry.  
Located at `/opt/forgerange/backend`.

Key routes (planned):  
/api/users
/api/events
/api/targets
/api/anchors

### 🌐 Frontend — Next.js (“Creator Portal”)  
User-facing web interface styled with **Tailwind CSS** and **shadcn/ui**.  
Located at `/opt/forgerange/frontend`.

### 📊 Analytics Layer — LRS & Grafana  
- **Yet Analytics SQL LRS v0.9.0** (systemd service @ `192.168.100.201:8080`)  
- **Grafana** dashboards @ `192.168.100.201:3000`  
  - LRS activity timelines  
  - Team & player leaderboards  
  - Dreyfus progression visuals  

### 🗄️ Database Layer — PostgreSQL 16  
Shared data backbone for ForgeRange and LRS.  
Schemas include:
- `public` – xAPI profiles, verbs, activities  
- `purser` – event telemetry & mappings  
- `forgerange` – users, teams, targets, scoring  

---

## 🔗 xAPI Integration  
Implements the [Purser 3.0 architecture](./sws_reference.txt):  
1. ForgeRange emits events (anchors captured, actions taken).  
2. Events → `purser.event_*_raw` tables.  
3. Connector translates to xAPI statements and POSTs to LRS.  
4. Grafana visualizes via LRS PostgreSQL backend.

---

## 🚀 Developer Setup  

### 1️⃣ Connect with VS Code Remote SSH  
Update `~/.ssh/config` on your workstation:  
```bash
Host forgerange
    HostName 192.168.100.202
    User sadmin
    IdentityFile ~/.ssh/id_ed25519
In VS Code: Remote Explorer → SSH Targets → forgerange
Open folder → /opt/forgerange.

2️⃣ Python Backend Setup
cd /opt/forgerange/backend
python3 -m venv venv
source venv/bin/activate
pip install -f requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8080
3️⃣ Frontend Setup
cd /opt/forgerange/frontend
npm install
npm run dev


Visit http://192.168.100.202:3000.

4️⃣ Apache Integration

/etc/apache2/sites-available/forgerange.conf

<VirtualHost *:80>
    ServerName forgerange.local
    DocumentRoot /var/www/forgerange/frontend/out
    ProxyPass /api http://127.0.0.1:8080/api
    ProxyPassReverse /api http://127.0.0.1:8080/api
</VirtualHost>


Then:

sudo a2ensite forgerange.conf
sudo systemctl reload apache2

🧩 Functional Modules (Phase 1 Baseline)

Event Framework – registration, phases, roles

Analytics – persistent metrics & exports

Play Modes – Learn, Practice, Assess, Compete

Users & Teams – roles, permissions, progression

Targets & Infrastructure – metadata + CVSS tracking

Scoring – anchors, dynamic weighting, time bonuses

Interoperability – xAPI, Proxmox, MQTT, StoryWorld

Visualization – Grafana dashboards + range map

Admin/Ops – automation, audit logs, archives

Branding/UX – dark cyber theme with hexagon motif

🧠 Developer Reference

ForgeRange_Functional_Requirements.pdf

ForgeRange_Phase1_Summary.md

sws_reference.txt
 — xAPI schema & Purser mapping

10192025_Creator Frontend (Next.Js app — the Studio).pdf

10192025_Beats.pdf

🧰 Git Workflow
# Stage and commit changes
git add .
git commit -m "Describe your change"

# Push to GitHub
git push

# Pull updates
git pull

🧭 Next Phase (Planned)

Build out FastAPI routes (/api/users, /api/events, /api/targets)

Add JWT auth layer and team management

Implement xAPI emitter bridge → Yet LRS

Create first Grafana dashboards for event scoring

Begin Phase 2 range manager UI integration

🪪 License

MIT License

Maintained by Tim Rosenberg — Dire Wolf Security / ForgeRange Project


---

### ✅ Add and Push
```bash
cd /opt/forgerange
git add README.md
git commit -m "Add Phase 1 README scaffold"
git push
