# HarmLock – AI-Powered Cyberbullying Detection and Prevention System

HarmLock is an enterprise-style cybersecurity web application focused on YouTube cyberbullying detection, explainable incident review, digital evidence preservation, severity-based comment moderation workflows, and structured cybercrime report preparation.

> **Current Implementation Status:**  
> This repository currently contains the **complete interactive frontend prototype (`harmlock-web`)** running in transparent **Demo Mode** (with simulated AI predictions, mock Google OAuth 2.0 channel authorization, and sample datasets) alongside the team's architecture blueprint ([`HarmLock_Technology_Stack_and_Team_Responsibility_Division.pdf`](./HarmLock_Technology_Stack_and_Team_Responsibility_Division.pdf)).  
> Backend REST APIs (FastAPI), PostgreSQL persistence, live YouTube Data API v3 integration, and DistilBERT + Bi-LSTM/Bi-GRU + LIME/SHAP inference services are **not yet implemented** in this repository and are documented as planned modules in the architecture specification.

---

## Implemented Modules (Frontend Prototype)

### Authentication (`src/pages/auth/AuthPages.tsx`)
- Landing / welcome screen, Sign In, User Registration, Forgot Password, and Reset Password views (Demo authentication state).
- Role switching between **Normal User View** and **Creator Workspace**.

### Normal User Workspace (`src/pages/normal/`)
- **Personal Dashboard (`NormalDashboardPage.tsx`)**: Severity metrics (`Severe`, `Moderate`, `Low`, `Neither`), incident trends, alerts, quick actions, and evidence/report access.
- **Search & Discover (`SearchDetectPage.tsx`)**: Person, issue/topic, and combined keyword search simulation with severity-first ordering and source YouTube links.
- **Latest Detected (`LatestDetectedPage.tsx`)**: Detailed detection results with severity filtering, AI explanation triggers, and evidence capture actions.

### Creator Workspace (`src/pages/creator/`)
- **Mock Google OAuth 2.0 & YouTube Channel Authorization (`src/components/youtube-oauth/`)**: Multi-step Demo flow (`GoogleAccountSelection`, `OAuthConsentSimulation`, `ChannelSelection`, `PermissionReview`, `ConnectionVerification`, `ConnectionErrorHandler`) redirecting to `CreatorDashboardPage`.
- **Creator Dashboard (`CreatorDashboardPage.tsx`)**: Connected channel status card, comment severity breakdown, monitoring metrics, and recent incident summaries.
- **Channel Monitoring (`ChannelMonitoringPage.tsx`)**: Monitored channel overview, synchronization controls, and moderation overview.
- **Videos & Comments (`VideosCommentsPage.tsx`)**:
  - Four official severity categories (`Severe`, `Moderate`, `Low`, `Neither`) plus `Unclassified` separation.
  - Severity-based demo moderation workflow (`Severe` auto-rejection according to configurable thresholds with evidence preservation; `Moderate` manual review; `Low` and `Neither` no action required).
  - **Creator Comment Review** modal with **Approve / Keep Visible**, **Hold for Review**, **Flag for Audit**, **Manual Reject (Demo)**, and **Generate Incident Report** (single-comment Report Preview, PDF generation, and persistence to `Reports → Generated Reports` without altering or deleting the YouTube comment).
  - Demo moderation action history log.
- **Channel Settings (`ChannelSettingsPage.tsx`)**: Connected Google/YouTube account controls, Re-authorize / Disconnect channel actions, permission overview, and configurable **Severity Threshold Settings (Demo)**.

### Shared Evidence, Reports, Notifications & Settings (`src/pages/shared/`, `src/components/reports/`, `src/utils/`)
- **Digital Evidence & Report Generation (`EvidenceReportModal.tsx`, `ReportsPage.tsx`, `ReportViewModal.tsx`, `pdfExport.ts`)**:
  - Evidence capture with original comment text, author handle, comment ID, video metadata, canonical YouTube URL, timestamps, and missing-field indicators.
  - Editable **Draft** reports and **Generated Reports** preserving immutable captured evidence snapshots.
  - Client-side PDF complaint export via **jsPDF** (`downloadCybercrimeReportPdf`) for user review and manual authority submission (no automated submission to authorities).
- **Notifications (`NotificationsPage.tsx`)**: Severity-prioritized alerts, read/unread state, and notification preferences.
- **Settings (`SettingsPage.tsx`)**: General, notification, privacy, integration, and theme preferences.

---

## Tech Stack (Implemented Frontend)

- **Framework**: React 19 + TypeScript 5.7
- **Build Tool**: Vite 6
- **Styling & Icons**: Tailwind CSS v4 + `lucide-react`
- **PDF Generation**: `jspdf`

---

## Project Structure

```text
CyberBullying/
├── .env.example                                                  # Environment variable template (placeholders only)
├── .gitignore                                                    # Excludes node_modules, dist, local .env files, caches
├── HarmLock_Technology_Stack_and_Team_Responsibility_Division.pdf # System architecture & team implementation blueprint
├── index.html                                                    # Application HTML entry point
├── package.json                                                  # Frontend scripts and dependencies
├── package-lock.json
├── README.md
├── tsconfig.json / tsconfig.app.json / tsconfig.node.json
├── vite.config.ts
└── src/
    ├── App.tsx                                                   # RootRouter & workspace view routing
    ├── main.tsx                                                  # React entry mount
    ├── index.css                                                 # Global styles & Tailwind v4 configuration
    ├── components/
    │   ├── BrandLogo.tsx
    │   ├── VideoThumbnail.tsx
    │   ├── graphics/                                             # CyberBackground.tsx
    │   ├── layout/                                               # AppShell.tsx (sidebar & topbar navigation)
    │   ├── reports/                                              # EvidenceReportModal.tsx, ReportViewModal.tsx
    │   ├── ui/                                                   # Badges, ModalDialog, Primitives, ToastRegion
    │   └── youtube-oauth/                                        # Simulated Google OAuth 2.0 & YouTube workflow
    ├── context/
    │   └── HarmLockContext.tsx                                   # Central Demo Mode application state & actions
    ├── data/
    │   ├── mockData.ts                                           # Sample videos, comments, alerts, evidence & reports
    │   └── youtubeOAuthMock.ts                                   # Fictional demo Google accounts & YouTube channels
    ├── pages/
    │   ├── auth/                                                 # AuthPages.tsx
    │   ├── creator/                                              # CreatorDashboard, ChannelMonitoring, VideosComments, ChannelSettings
    │   ├── normal/                                               # NormalDashboard, SearchDetect, LatestDetected
    │   └── shared/                                               # ReportsPage, NotificationsPage, SettingsPage
    ├── services/
    │   ├── apiClient.ts                                          # REST client stub with Demo Mode fallback
    │   ├── moderationEngine.ts                                   # Frontend severity-threshold moderation simulation
    │   ├── youtubeOAuthMockService.ts                            # Simulated OAuth handshake & error testing
    │   └── youtubeService.ts                                     # YouTube API v3 frontend service boundary
    ├── types/
    │   └── harmlock.ts                                           # Shared TypeScript interfaces
    └── utils/
        └── pdfExport.ts                                          # jsPDF cybercrime incident report generator
```

---

## Local Development Setup

### Prerequisites
- Node.js 18+ and npm

### Installation & Running

```bash
# 1. Install dependencies
npm install

# 2. Optional: create local env file from template (defaults to Demo Mode)
cp .env.example .env.local

# 3. Start the Vite development server
npm run dev

# 4. Build TypeScript & production bundle
npm run build
```

### Environment Variables (`.env.example`)
- `VITE_API_BASE_URL` — Backend API base URL (leave empty to run in Demo Mode).
- `VITE_ENABLE_LIVE_BACKEND` — Set to `"true"` only when live FastAPI backend endpoints are connected (`false` by default).

> **Security Note:** Never store OAuth `client_secret`, refresh tokens, database URLs, or API keys inside frontend environment variables or commit `.env` files to version control.

---

## System Safeguards & Design Principles

- **AI Predictions vs. Verified Facts**: Severity classifications (`Severe`, `Moderate`, `Low`, `Neither`), confidence percentages, and explanation highlights are automated indicators and are explicitly distinguished from verified harmful conduct or legal proof.
- **No Unverified Auto-Submission**: HarmLock generates editable reports and downloadable PDFs for human review; it does not claim automatic filing with Cyber Cell or law-enforcement portals.
- **No Fabricated Missing Evidence**: Missing author, video, or timestamp metadata is surfaced transparently rather than invented.
