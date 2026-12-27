# SMART ATTEND
## Product Requirements Document (PRD)
### AI-Powered Classroom Activity Analyzer

**Version:** 1.1 — Final Lean MVP  
**Date:** 27 December 2026  
**Project Type:** Hackathon Prototype  
**Platform:** Web Application  
**Primary Domain:** Artificial Intelligence & Machine Learning  
**Target User:** Teachers

---

# 1. PRODUCT OVERVIEW

## 1.1 Product Description

Smart Attend adalah aplikasi web berbasis Computer Vision yang membantu guru memahami dinamika aktivitas visual kelas melalui analisis video secara real-time.

Aplikasi menggunakan webcam sebagai sumber video untuk mendeteksi keberadaan manusia, memperkirakan pose tubuh, mengklasifikasikan aktivitas visual, dan mengolah hasil deteksi menjadi metrik aktivitas kelas.

Smart Attend kemudian menggunakan AI untuk menghasilkan ringkasan dan rekomendasi berdasarkan hasil analisis tersebut.

Produk ini bukan aplikasi absensi biasa.

Fokus utamanya adalah mengubah visual signals dari ruang kelas menjadi informasi yang dapat membantu guru mengevaluasi kondisi pembelajaran.

## 1.2 Product Vision

Membantu guru memahami dinamika aktivitas kelas melalui teknologi Computer Vision dan actionable insights.

## 1.3 Tagline

"Beyond Attendance, Towards Classroom Intelligence."

## 1.4 Core Value Proposition

Smart Attend memungkinkan guru:
- Memantau aktivitas visual kelas melalui webcam.
- Melihat estimasi postur dan pergerakan manusia.
- Memahami perubahan distribusi aktivitas.
- Mendapatkan ringkasan aktivitas berbasis AI.
- Menggunakan insight sebagai bahan evaluasi pembelajaran.

---

# 2. PROBLEM AND SOLUTION

## 2.1 Problem Statement

Guru perlu memperhatikan berbagai aktivitas siswa selama pembelajaran berlangsung.

Namun, perubahan dinamika aktivitas kelas tidak selalu mudah diamati dan didokumentasikan secara konsisten.

Guru membutuhkan informasi tambahan untuk memahami perubahan aktivitas kelas dan menentukan apakah kondisi tersebut perlu diperiksa lebih lanjut.

## 2.2 Proposed Solution

Smart Attend mengintegrasikan:
1. Webcam-based monitoring.
2. Human detection and pose estimation.
3. Activity classification.
4. Classroom activity analytics.
5. AI-generated activity summary.

Sistem berfungsi sebagai alat bantu observasi, bukan pengganti penilaian guru.

---

# 3. MVP SCOPE

MVP hanya memiliki empat fitur utama.

## FEATURE 01 — LIVE CAMERA MONITORING

Purpose:

Memberikan akses kepada guru untuk memulai dan menghentikan pemantauan melalui webcam.

Features:
- Request webcam permission.
- Display live camera preview.
- Start monitoring.
- Stop monitoring.
- Display camera connection status.
- Display monitoring duration.
- Handle camera permission errors.
- Handle disconnected camera.

Acceptance Criteria:
- Browser dapat mengakses webcam.
- Live preview tampil dengan benar.
- Monitoring hanya berjalan setelah pengguna menekan Start.
- Pengguna dapat menghentikan monitoring kapan saja.
- Kamera berhenti ketika monitoring dihentikan.
- Error kamera ditampilkan dengan jelas.

Tidak perlu camera management atau CCTV configuration pada MVP.

## FEATURE 02 — COMPUTER VISION ACTIVITY DETECTION

Purpose:

Mendeteksi manusia dan mengestimasi aktivitas visual melalui webcam.

Technology:
- Python.
- OpenCV.
- YOLO Pose.
- FastAPI.

Detection pipeline:

Camera Frame
→ Image Preprocessing
→ Human Detection
→ Pose Estimation
→ Activity Classification
→ Temporal Smoothing
→ Detection Result

### Activity Categories

**Sitting**
Estimasi konfigurasi pose yang menunjukkan postur duduk.

**Standing**
Estimasi konfigurasi pose yang menunjukkan postur berdiri.

**Moving**
Terdapat perubahan posisi manusia antar-frame berdasarkan tracking sementara.

**Unknown**
Sistem tidak memiliki informasi visual yang cukup untuk mengklasifikasikan aktivitas.

### Detection Output

Setiap detection result minimal memiliki:
- Bounding box.
- Detection confidence.
- Pose keypoints.
- Activity label.
- Activity confidence.
- Temporary tracking ID.

Temporary tracking ID hanya digunakan untuk menghubungkan deteksi antar-frame. ID tidak boleh digunakan untuk mengenali identitas asli seseorang.

### Visual Overlay

Frontend menampilkan:
- Bounding boxes.
- Pose skeleton.
- Activity labels.
- Detection count.

Acceptance Criteria:
- Model berhasil mendeteksi lebih dari satu orang.
- Bounding box tampil pada video.
- Pose keypoints dapat divisualisasikan.
- Aktivitas dapat diklasifikasikan.
- Movement didasarkan pada perubahan posisi antar-frame.
- Unknown digunakan ketika hasil tidak meyakinkan.
- Sistem dapat berjalan secara kontinu.
- Pengguna dapat menghentikan proses dengan aman.

## FEATURE 03 — CLASSROOM ACTIVITY ANALYTICS

Purpose:

Mengubah hasil deteksi Computer Vision menjadi informasi aktivitas kelas.

Metrics:
- Total detected people.
- Sitting count.
- Standing count.
- Moving count.
- Unknown count.
- Activity distribution.
- Activity trend over time.

Dashboard visualization:
- Activity summary.
- Activity distribution chart.
- Activity trend chart.
- Session duration.
- Recent activity updates.

Data diperbarui secara berkala berdasarkan hasil pemrosesan aktual.

Gunakan agregasi per interval, misalnya setiap 5 detik, bukan menyimpan setiap frame sebagai event database.

Acceptance Criteria:
- Dashboard menampilkan hasil deteksi aktual.
- Metrik diperbarui selama monitoring.
- Grafik menunjukkan perubahan aktivitas.
- Data tidak menggunakan angka palsu.
- Jika tidak ada detection, tampilkan empty state yang sesuai.

## FEATURE 04 — AI CLASSROOM INSIGHTS

Purpose:

Menghasilkan ringkasan dan rekomendasi berdasarkan metrik aktivitas kelas.

AI Provider:
Gemini API.

AI hanya digunakan setelah analytics menghasilkan data yang cukup.

Input:
- Monitoring duration.
- Activity distribution.
- Activity trend.
- Detection confidence.
- Data quality.
- Number of detected people.

Output:
- Insight title.
- Activity summary.
- Observed pattern.
- Recommendation.
- Severity.
- Evidence.

Example:

Title:
Classroom Activity Pattern Changed

Summary:
The distribution of detected sitting and standing postures changed during the monitoring session.

Observed Pattern:
Standing activity increased during the final observation interval.

Recommendation:
The teacher may review the classroom situation and determine whether additional assistance or classroom adjustment is needed.

Important Rules:
- AI tidak boleh mengarang data.
- AI tidak boleh menyimpulkan tingkat konsentrasi dari postur.
- AI tidak boleh mendiagnosis kondisi psikologis.
- AI tidak boleh mengidentifikasi siswa bermasalah.
- AI tidak boleh memberikan keputusan otomatis.
- Setiap rekomendasi harus dapat diperiksa guru.
- AI harus mengakui keterbatasan ketika data tidak memadai.

AI insight dibuat berdasarkan data agregasi aktual, bukan berdasarkan permintaan untuk menganalisis video secara langsung.

Acceptance Criteria:
- Insight dihasilkan dari metrik yang benar-benar tersedia.
- Response menggunakan JSON schema yang tervalidasi.
- API failure ditangani.
- Hasil dapat ditampilkan di dashboard.
- Pengguna dapat mencoba generate insight setelah sesi memiliki data yang cukup.

---

# 4. OUT OF SCOPE

Fitur berikut tidak akan dibangun pada MVP:

- User authentication.
- Multi-user management.
- School management.
- Classroom CRUD.
- Student database.
- Facial recognition.
- Attendance identification.
- Emotion recognition.
- Individual student tracking profiles.
- CCTV RTSP integration.
- Raspberry Pi integration.
- IoT hardware integration.
- Cloud video storage.
- Advanced intervention management.
- Multi-school analytics.
- Mobile application.
- Custom model training.

Fokus pada satu alur monitoring yang berfungsi dari awal hingga akhir.

---

# 5. TECHNOLOGY STACK

## Frontend

- Next.js.
- JavaScript.
- Tailwind CSS.
- shadcn/ui.
- Lucide Icons.
- Recharts.

## Backend

- Python.
- FastAPI.
- WebSocket.
- Pydantic.

## Computer Vision

- OpenCV.
- Ultralytics YOLO Pose.
- COCO human pose keypoints.

## AI

- Gemini API.
- Structured JSON response validation.

## Local Persistence

- SQLite.
- Python sqlite3.

Database lokal digunakan untuk menyimpan riwayat sesi dan metrik agregasi.

Tidak perlu Supabase atau cloud database untuk MVP.

## Deployment

- Frontend: Vercel atau deployment alternatif yang mendukung kebutuhan aplikasi.
- Backend: local development terlebih dahulu.
- Computer Vision: server Python dengan akses webcam yang sesuai.

Catatan: deployment webcam memerlukan konteks browser yang aman (HTTPS atau localhost) dan arsitektur backend yang dapat diakses oleh browser. Jangan mengasumsikan kamera lokal otomatis dapat diakses server cloud.

Periksa lisensi model dan dependency sebelum memilih model final. Dokumentasikan model, versi, sumber weights, dan lisensinya.

---

# 6. SYSTEM ARCHITECTURE

Gunakan monorepo sederhana.

Camera Input
↓
Next.js Camera Client
↓
WebSocket
↓
FastAPI
↓
OpenCV Frame Processing
↓
YOLO Pose
↓
Activity Classifier
↓
Temporal Smoothing
↓
Activity Aggregator
↓
SQLite
↓
Next.js Dashboard
↓
Gemini AI Insight

Frontend bertanggung jawab atas:
- Camera access.
- User interface.
- Monitoring controls.
- Detection visualization.
- Analytics visualization.
- AI insight display.

Backend bertanggung jawab atas:
- Receiving frames.
- Computer Vision processing.
- Activity classification.
- Aggregating metrics.
- Local persistence.
- AI insight generation.

Jangan membuat arsitektur microservices.

Cukup satu frontend application dan satu Python backend service.

---

# 7. COMPUTER VISION REQUIREMENTS

## 7.1 Pose Estimation

Gunakan pretrained YOLO Pose yang mendukung 17 COCO keypoints.

Keypoints:
- Nose.
- Left eye.
- Right eye.
- Left ear.
- Right ear.
- Left shoulder.
- Right shoulder.
- Left elbow.
- Right elbow.
- Left wrist.
- Right wrist.
- Left hip.
- Right hip.
- Left knee.
- Right knee.
- Left ankle.
- Right ankle.

## 7.2 Activity Classification

Pisahkan classifier dari detector.

Sitting:
Gunakan estimasi hubungan torso, hip, knee, dan konfigurasi tubuh.

Standing:
Gunakan estimasi posisi torso dan kaki.

Moving:
Gunakan perubahan posisi bounding box atau pose melalui tracking sementara antar-frame.

Unknown:
Gunakan ketika confidence tidak mencukupi, pose tidak lengkap, atau terjadi occlusion.

Classification thresholds harus configurable.

Jangan menganggap postur sebagai bukti perilaku, emosi, perhatian, atau pemahaman.

## 7.3 Temporal Smoothing

Gunakan:
- Short history of classifications.
- Majority voting atau moving average.
- Minimum confidence threshold.
- Minimum observation duration.

Tujuannya mengurangi perubahan label yang terlalu cepat.

## 7.4 Initial Performance Target

- Target processing: 5–10 FPS.
- Frame resizing.
- Asynchronous processing.
- Configurable confidence threshold.
- Graceful error handling.

Angka ini merupakan target pengembangan yang harus diuji pada hardware aktual.

Jangan mengklaim real-time performance sebelum melakukan benchmark.

---

# 8. REPOSITORY STRUCTURE

smart-attend/

├── apps/
│   └── web/
│       ├── app/
│       │   ├── page.js
│       │   └── layout.js
│       ├── components/
│       │   ├── monitoring/
│       │   │   ├── camera-view.js
│       │   │   ├── detection-overlay.js
│       │   │   └── monitoring-controls.js
│       │   ├── analytics/
│       │   │   ├── activity-summary.js
│       │   │   └── activity-charts.js
│       │   ├── insights/
│       │   │   └── insight-panel.js
│       │   └── ui/
│       ├── hooks/
│       │   ├── use-camera.js
│       │   └── use-monitoring.js
│       ├── lib/
│       │   ├── api.js
│       │   └── websocket.js
│       └── package.json
│
├── services/
│   └── vision/
│       ├── app/
│       │   ├── main.py
│       │   ├── config.py
│       │   ├── api/
│       │   │   ├── routes.py
│       │   │   └── websocket.py
│       │   ├── core/
│       │   │   ├── detector.py
│       │   │   ├── pose_estimator.py
│       │   │   ├── activity_classifier.py
│       │   │   └── temporal_smoother.py
│       │   ├── analytics/
│       │   │   └── aggregator.py
│       │   ├── services/
│       │   │   ├── insight_service.py
│       │   │   └── session_service.py
│       │   └── database/
│       │       ├── connection.py
│       │       └── repository.py
│       ├── models/
│       ├── tests/
│       └── requirements.txt
│
├── docs/
│   ├── architecture.md
│   └── setup.md
│
├── .env.example
├── .gitignore
├── README.md
└── PRD.md

Keep the structure simple. Adjust only when implementation genuinely requires it.

---

# 9. DATA CONTRACT

## 9.1 Detection Result

Example WebSocket response:

{
  "type": "detection_result",
  "timestamp": "2026-12-27T08:00:00Z",
  "detections": [
    {
      "track_id": 1,
      "bbox": [100, 80, 220, 360],
      "detection_confidence": 0.92,
      "activity": "sitting",
      "activity_confidence": 0.87,
      "keypoints": []
    }
  ],
  "metrics": {
    "total_detected": 1,
    "sitting": 1,
    "standing": 0,
    "moving": 0,
    "unknown": 0
  }
}

The example is a schema illustration, not hardcoded production data.

## 9.2 Activity Metrics

Store aggregated metrics:

{
  "session_id": "uuid",
  "interval_start": "timestamp",
  "interval_end": "timestamp",
  "total_detected": 5,
  "sitting_count": 3,
  "standing_count": 1,
  "moving_count": 1,
  "unknown_count": 0
}

Use consistent aggregation logic.

Avoid adding counts from every frame as if they represented unique people.

Prefer per-frame counts and interval averages or another clearly documented metric.

## 9.3 Session History

Store:
- Session ID.
- Start time.
- End time.
- Duration.
- Aggregated metrics.
- AI insight.
- Session status.

Use SQLite with appropriate indexes and database constraints.

Do not store raw video or face data.

---

# 10. API SPECIFICATION

Base URL:

http://localhost:8000/api/v1

REST:

POST /sessions
GET /sessions
GET /sessions/{session_id}
PATCH /sessions/{session_id}/stop

GET /sessions/{session_id}/metrics
POST /sessions/{session_id}/insights

WebSocket:

ws://localhost:8000/ws/monitoring/{session_id}

WebSocket responsibilities:
- Receive image frames.
- Validate payload size and format.
- Process frames.
- Return detection results.
- Return aggregated metrics.
- Handle disconnects.
- Handle session termination.

Use Pydantic for validation.

Implement basic request limits and meaningful error responses.

Do not expose internal stack traces or API credentials.

---

# 11. UI/UX REQUIREMENTS

## 11.1 Design Direction

Create a professional, minimal, analytical SaaS interface.

Visual character:
- Clean.
- Modern.
- Functional.
- Data-focused.
- Calm.
- Professional.

Default theme: Light.

Use:
- Neutral background.
- Dark navy text.
- Restrained accent colors.
- Clear typography.
- Consistent spacing.
- Lucide icons.
- Subtle borders.
- Restrained shadows.

Avoid:
- Excessive gradients.
- Excessive glassmorphism.
- Random colorful cards.
- Generic AI dashboard templates.
- Excessive rounded containers.
- Oversized headings.
- Unnecessary decorative graphics.

## 11.2 Single Dashboard

The MVP should use one primary dashboard with clearly separated sections.

Header:
- Smart Attend logo/name.
- Product description.
- Monitoring status.

Main content:

A. Camera Monitoring
- Large camera preview.
- Detection overlays.
- Start / Stop buttons.
- Camera status.

B. Activity Summary
- Total detected.
- Sitting.
- Standing.
- Moving.
- Unknown.

C. Activity Analytics
- Distribution chart.
- Trend chart.
- Monitoring duration.

D. AI Insights
- Generate insight action.
- Insight summary.
- Observed patterns.
- Recommendation.
- Data quality indicator.

E. Session History
- Recent sessions.
- Session duration.
- Activity summary.
- View session details.

Avoid unnecessary pages and complex navigation.

## 11.3 UI States

Every major component must handle:
- Loading.
- Empty.
- Success.
- Error.
- Disconnected.
- Insufficient data.

Do not leave blank areas when data is unavailable.

Use clear, helpful user-facing messages.

---

# 12. ANTI-SLOP AI RULES

These rules are mandatory for all implementation work.

## 12.1 Build a Real Product

The goal is not to generate visually impressive screens.

The goal is to deliver a working Computer Vision product.

Every feature must have a real purpose.

## 12.2 No Fake Functionality

STRICTLY PROHIBITED:
- Fake webcam feeds.
- Fake bounding boxes.
- Fake pose detection.
- Fake real-time statistics.
- Hardcoded analytics presented as actual data.
- Fake AI responses presented as Gemini output.
- Non-functional buttons.
- Dead navigation.
- Forms that do not perform their advertised action.

If a feature is incomplete, state it clearly.

Development fixtures are allowed only when explicitly marked as DEMO DATA and isolated from production behavior.

## 12.3 No Generic AI Design

Do not:
- Generate generic SaaS dashboards.
- Add meaningless KPI cards.
- Use gradients as a substitute for visual hierarchy.
- Put every element inside a card.
- Add decorative AI elements without purpose.
- Add charts without meaningful data.
- Use excessive animation.

Design the interface around the camera monitoring experience.

## 12.4 No Overengineering

Do not introduce:
- Microservices.
- Redux without a demonstrated need.
- Complex state management.
- Unnecessary dependency libraries.
- Unnecessary abstraction layers.
- Duplicate utilities.
- Complex database schemas.
- Unnecessary configuration systems.

Prefer simple, modular, readable implementations.

## 12.5 Engineering Quality

Mandatory:
- Proper error handling.
- Input validation.
- Environment variable management.
- No hardcoded secrets.
- No unused imports.
- No dead code.
- Clear naming conventions.
- Separation of concerns.
- Tests for critical business logic.
- Meaningful documentation.

Do not suppress exceptions to make the application appear successful.

## 12.6 AI Honesty

Computer Vision performs visual detection and classification.

Deterministic analytics calculates metrics.

Gemini produces language-based summaries from those metrics.

Do not mix these responsibilities.

Never let an LLM invent visual evidence.

Validate structured AI responses before displaying them.

## 12.7 Development Discipline

Before creating a feature:
- Understand the requirement.
- Inspect the existing implementation.
- Check whether a suitable component already exists.
- Implement the simplest reliable solution.

After creating a feature:
- Run it.
- Test it.
- Verify its behavior.
- Report actual results.

Do not claim success without evidence.

---

# 13. PRIVACY AND SECURITY

Mandatory requirements:

1. No facial recognition.
2. No biometric identification.
3. No emotion recognition.
4. No individual student profiles.
5. No raw video storage by default.
6. Process frames in memory.
7. Camera activation requires user consent.
8. Display monitoring status clearly.
9. Provide an immediate stop action.
10. Use consenting adults for demonstrations where possible.
11. Keep Gemini credentials on the backend.
12. Do not send raw video to Gemini.
13. Store aggregated metrics instead of identifiable visual records.

The application is an observational decision-support tool.

It must never autonomously label an individual student as inattentive, problematic, or academically at risk.

---

# 14. IMPLEMENTATION PHASES

Follow this order.

## PHASE 1 — Computer Vision Proof of Concept

Priority: CRITICAL.

Tasks:
- Inspect Python environment.
- Check available webcam.
- Check CPU/GPU capabilities.
- Install dependencies.
- Load pretrained YOLO Pose.
- Implement person detection.
- Implement pose estimation.
- Draw bounding boxes and skeletons.
- Implement basic activity classification.
- Test with multiple people.

Definition of Done:

A local Python program opens the webcam and displays actual human detection, pose skeletons, and activity classifications.

Do not build the dashboard before this works.

## PHASE 2 — Backend Integration

Tasks:
- Setup FastAPI.
- Implement frame processing.
- Implement WebSocket.
- Implement detection response schema.
- Implement aggregation logic.
- Implement SQLite persistence.

Definition of Done:

A frontend-compatible WebSocket can send frames and receive actual detection results.

## PHASE 3 — Frontend Dashboard

Tasks:
- Setup Next.js.
- Implement webcam access.
- Implement camera preview.
- Implement WebSocket client.
- Render bounding boxes and skeletons.
- Display activity metrics.
- Display activity charts.
- Implement session controls.

Definition of Done:

The browser can display actual webcam processing results from the Python backend.

## PHASE 4 — AI Insights

Tasks:
- Setup Gemini API.
- Create insight prompt.
- Send aggregated metrics.
- Validate JSON output.
- Display insight.
- Handle API errors and insufficient data.

Definition of Done:

Gemini generates a grounded summary from actual session analytics.

## PHASE 5 — Finalization

Tasks:
- End-to-end testing.
- Fix critical bugs.
- Improve UX.
- Verify privacy requirements.
- Write README.
- Prepare demo.

Definition of Done:

The complete product workflow can be demonstrated without fake detection or fabricated AI results.

---

# 15. ACCEPTANCE CRITERIA

The Lean MVP is considered complete when:

[ ] Webcam access works.

[ ] Live camera preview works.

[ ] YOLO Pose detects multiple people.

[ ] Bounding boxes are displayed.

[ ] Pose keypoints are displayed.

[ ] Sitting classification works on tested examples.

[ ] Standing classification works on tested examples.

[ ] Moving classification works using temporal tracking.

[ ] Unknown classification handles uncertain detections.

[ ] WebSocket communication works.

[ ] Frontend receives actual detection results.

[ ] Activity metrics are calculated.

[ ] Activity charts display actual session data.

[ ] Session metrics are saved locally.

[ ] Gemini generates a grounded insight.

[ ] Error and empty states are implemented.

[ ] Camera can be stopped safely.

[ ] README contains working setup instructions.

---

# 16. HACKATHON DEMO FLOW

The presentation should demonstrate one complete scenario.

1. Open Smart Attend.
2. Show the product dashboard.
3. Allow camera access.
4. Start monitoring.
5. Show multiple people being detected.
6. Show pose skeletons and bounding boxes.
7. Demonstrate different visual activities.
8. Show activity distribution.
9. Demonstrate changes in activity over time.
10. Generate AI insight.
11. Show a recommendation for teacher review.
12. End the session and show its summary.

Use actual webcam footage and actual model processing.

Do not use fake overlays or prewritten AI responses as if they were generated live.

---

# 17. OPENCODE DEVELOPMENT INSTRUCTIONS

You are a senior full-stack engineer and Computer Vision engineer.

Your job is to build Smart Attend according to this PRD.

Important instructions:

1. Read this entire PRD before coding.
2. Inspect the repository and environment.
3. Do not assume dependencies are installed.
4. Do not overwrite existing working code.
5. Follow the defined MVP scope.
6. Do not introduce features outside the scope without asking.
7. Follow all ANTI-SLOP AI rules.
8. Prioritize Computer Vision before frontend polish.
9. Implement incrementally.
10. Test every critical feature.

Do not attempt to implement everything in one operation.

After each phase, provide:

- What was implemented.
- Files created or modified.
- Commands executed.
- Tests performed.
- Actual test results.
- Remaining limitations.
- Next recommended task.

Do not fabricate test results.

Do not claim a feature works without running or otherwise verifying it.

If a dependency, API key, model weight, or hardware requirement is unavailable, report the blocker and provide a clear setup instruction.

Do not silently replace a real feature with a mock.

---

# 18. FIRST TASK FOR OPENCODE

Start with PHASE 1 only.

Do not build Next.js yet.

First:

1. Inspect the development environment.
2. Check Python version.
3. Check webcam availability.
4. Check hardware acceleration.
5. Select an appropriate lightweight pretrained YOLO Pose model.
6. Verify the model license.
7. Create a minimal Python project.
8. Implement webcam capture.
9. Implement human detection.
10. Implement pose estimation.
11. Implement activity classification.
12. Display actual results using OpenCV.

Keep modules separate:

- detector.py
- pose_estimator.py
- activity_classifier.py
- temporal_smoother.py
- main.py

Do not add unnecessary architecture.

The first deliverable is a working local Computer Vision demonstration.

Wait for user review before starting PHASE 2.

---

# FINAL PRODUCT PRINCIPLE

Smart Attend must prove one thing exceptionally well:

It can transform real classroom video into measurable visual activity information and useful teacher-facing insights.

Build a small, reliable, honest product.

Do not build a large application merely to make the project appear sophisticated.