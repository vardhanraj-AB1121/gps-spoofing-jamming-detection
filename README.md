<div align="center">
 
# 🛰️ GPS Spoofing & Jamming Detection
 
### A layered, software-only defence that keeps a vehicle's navigation trustworthy — even when its GPS is being attacked.
 
**Sign every GPS packet. Cross-check it against the INS. Let a Kalman filter and an ML arbiter decide. Watch it all live.**
 
![Python](https://img.shields.io/badge/Python-3.9%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)
![XGBoost](https://img.shields.io/badge/XGBoost-ML_Arbiter-FF6600?style=for-the-badge)
![Streamlit](https://img.shields.io/badge/Streamlit-Dashboard-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white)
![HMAC](https://img.shields.io/badge/Auth-HMAC--SHA256-2E8B57?style=for-the-badge)
![NumPy](https://img.shields.io/badge/NumPy-pandas-013243?style=for-the-badge&logo=numpy&logoColor=white)
![UDP](https://img.shields.io/badge/Transport-UDP_sockets-1B7F8C?style=for-the-badge)
 
**Software-only** · **Two-laptop live demo** · **Real-data replay** · **Reproducible results**
 
</div>
 
---
 
## 📖 Overview
 
**GPS Spoofing & Jamming Detection** is an educational, data-level testbed that shows how a navigation system can notice — and survive — attacks on its GPS. A simulated vehicle produces a GPS fix and an inertial (INS) estimate every second. A second laptop acts as the attacker and can forge, replay, jam or "meacon" those fixes over UDP.
 
The defending laptop verifies every packet and every position with **four layers**. When an attack is confirmed it switches to **INS-only navigation**, raises a beep alarm, blocks the sender for 20 seconds, and returns to GPS after five clean seconds. Everything is logged to CSV and shown on a **Streamlit dashboard**.
 
> **Scope:** the project works on *data*, not radio signals. It does not transmit or receive RF. The HMAC scheme is an application-level demonstration in the spirit of Galileo OSNMA — it is **not** a claim that ordinary civil GPS is signed. Results come from simulated and replayed data, not from a certified navigation product.
 
## ✨ Features
 
| Capability | What it does |
|---|---|
| 🔐 **Signed GPS packets** | HMAC-SHA256 over version, sequence, timestamp, latitude, longitude and speed; 2 s freshness window and replay memory. |
| 📏 **Rule layer** | Flags speed gaps above 20 m/s, GPS–INS position gaps above 30 m, and 2 s without a fix (jamming). |
| 📈 **Kalman + chi-square layer** | INS-aided innovation tests over 1-step, 5 s and 15 s windows, calibrated to recent noise — built for slow drift. |
| 🤖 **ML arbiter (XGBoost)** | 30 per-second features; dismisses Kalman-only false alarms and adds confident alarms. |
| 🛡️ **Automatic defence** | INS-only navigation, beep alarm, 20 s sender block, 5 s recovery back to GPS + INS. |
| 🎮 **Nine-mode attacker console** | Jump, drift, false speed, jamming, replay, stolen-key jump/drift and meaconing. |
| 📊 **Live dashboard** | Status banner, 0–100 risk gauge, layer lights, vehicle map, packet counters, attack history and CSV/summary downloads. |
| 🌍 **Real-data replay** | Replays GeoLife trajectories and Google Smartphone Decimeter phone logs (real motion and real GPS noise). |
| 🧪 **Reproducible evaluation** | Randomized trials, signing study and replay study write reports, figures and CSV files to `results/`. |
| ✅ **Unit tests** | Authentication, detector core, Kalman layer, ML arbiter, replay and dashboard logic. |
 
---
 
## 🏗️ System Architecture
 
![GPS Spoofing and Jamming Detection system architecture](docs/architecture.png)
 
**High-level flow:**
 
```mermaid
flowchart LR
    V[Vehicle + INS] --> S[Satellite source<br/>signs fix, HMAC-SHA256]
    S -->|UDP 5005| R[Receiver front end<br/>signature, freshness, replay]
    A[Laptop B: Attacker] -->|forged, replayed, jam| R
    S -. eavesdrop UDP 5006 .-> A
    R --> D[Detector<br/>Rules, Kalman, ML arbiter]
    V -->|INS speed and position| D
    D --> N{Decision}
    N -->|attack| I[INS ONLY, beep, block sender 20 s]
    N -->|5 clean seconds| G[GPS + INS]
    N --> L[(data/live_log.csv)] --> UI[Streamlit dashboard]
```
 
| Layer | Checks | Catches |
|---|---|---|
| **0 · Signature** | HMAC, 2 s freshness, sequence number | forged, stale and replayed packets |
| **1 · Rules** | speed gap, position gap, no-fix time | jumps, false speed, jamming |
| **2 · Kalman + χ²** | innovation consistency over 1 s, 5 s, 15 s | slow drift |
| **3 · ML arbiter** | 30 engineered features | dismisses false alarms, adds confident alarms |
 
---
 
## 🧰 Technology Stack
 
| Area | Technology |
|---|---|
| Language | Python |
| Numerics and data | NumPy, pandas, joblib, matplotlib, geopy (geodesic distance) |
| Machine learning | XGBoost (trained on the GPU when available), scikit-learn |
| Security | `hmac` / `hashlib` (HMAC-SHA256) |
| Networking | UDP sockets with JSON packets (ports 5005 / 5006) |
| Dashboard | Streamlit, Plotly |
| Alerts | `winsound` on Windows, `afplay` on macOS |
| Real data | GeoLife trajectories, Google Smartphone Decimeter logs |
| Testing | `unittest`-style tests in `tests/` |
 
> Raw datasets, parsed caches, training matrices and secrets are **not** part of this repository.
 
## 🔄 How One Second Works
 
```text
Vehicle + INS move one step
   ↓
Satellite source signs the true fix (HMAC-SHA256)
   ↓
Attacker may forge / replay / jam / meacon over UDP
   ↓
Receiver verifies signature, 2 s freshness, sequence  →  bad packets rejected, sender blocked
   ↓
Rules → Kalman + chi-square → ML arbiter
   ↓
Attack?  yes → INS ONLY + beep + block 20 s      no → clean +1 s (5 clean seconds → GPS + INS)
   ↓
Log row written → dashboard refreshes
```
 
---
 
## 🎮 Attack Menu
 
| # | Mode | Key option | What happens with signing ON |
|---|---|---|---|
| 1 | Normal | – | attacker only listens |
| 2 | Forged jump (~1 km) | – | rejected: bad signature |
| 3 | Forged drift | – | rejected: bad signature |
| 4 | Forged speed (+50 m/s) | – | rejected: bad signature |
| 5 | Jamming | – | no fix for 2 s → **JAMMING**, INS only |
| 6 | Replay (10 s old) | – | rejected: stale / repeated sequence |
| 7 | Stolen-key jump | `--stolen-key` | passes the signature, caught by rules / Kalman / ML |
| 8 | Stolen-key drift | `--stolen-key` | passes the signature, caught by Kalman / ML |
| 9 | Meaconing (jam + replay previous packet) | `--stolen-key`* | stays inside the 2 s window, caught by the layers |
 
**What is the "stolen key"?** It is the shared HMAC secret. Starting the attacker with `--stolen-key` simulates an attacker who obtained it, so its packets are *validly signed* and only the navigation-consistency layers can catch them.
\*Mode 9 replays a genuine packet and does not use the key itself, but the console asks for the option.
 
---
 
## 📁 Repository Structure
 
```text
GPS_Live_Demo/
├── config.py                 # thresholds, network, noise and defence settings
├── core/                     # sim, auth (HMAC), gps_link (UDP), detector_core,
│                             # kalman_layer, attack_packets, alarm
├── ml/                       # features, generate_data, train, arbiter
├── models/
│   └── ml_arbiter/           # trained XGBoost model + meta.json
├── laptop_a/                 # detector_signed.py, dashboard.py, dash_logic.py
├── laptop_b/                 # attacker_signed.py
├── evaluation/               # randomized trials, signing study, replay study
├── replay/                   # GeoLife / Smartphone Decimeter loaders
├── tests/                    # unit tests
├── results/                  # archived figures and reports
├── docs/
│   └── architecture.png
├── datasets/  cache/         # empty — see "Real-Data Replay"
├── data/                     # live_log.csv is written here at run time
├── requirements.txt
├── .gitignore
└── README.md
```
 
**Not included in Git:** `datasets/` contents, `cache/*.pkl`, `data_ml/train_data.npz`, `data/live_log.csv`, virtual environments, `__pycache__/`, and any secret key. They are downloaded, generated or created locally when needed.
 
---
 
## ⚙️ Prerequisites
 
- **Python 3.9 or newer** and `pip`.
- Windows, Linux or macOS. Beep alarms use `winsound` (Windows) or `afplay` (macOS).
- **Two laptops on the same LAN** for the full demo, or one laptop using `127.0.0.1`.
- *Optional:* an NVIDIA GPU, only for retraining the ML arbiter faster.
- *Optional:* GeoLife and Smartphone Decimeter datasets for real-data replay.
 
## 🚀 Getting Started
 
### 1. Clone and install
 
```bash
git clone https://github.com/vardhanraj-AB1121/gps-spoofing-jamming-detection.git
cd gps-spoofing-jamming-detection
python -m venv .venv
.venv\Scripts\activate            # Linux / macOS: source .venv/bin/activate
pip install -r requirements.txt
```
 
### 2. Run the demo on one laptop
 
Open three terminals in the project folder:
 
```bash
# Terminal 1 — signed detector (Laptop A)
python laptop_a/detector_signed.py --eavesdrop 127.0.0.1
 
# Terminal 2 — live dashboard (Laptop A)
streamlit run laptop_a/dashboard.py
 
# Terminal 3 — attacker console (Laptop B)
python laptop_b/attacker_signed.py
```
 
For stolen-key attacks (modes 7–9) start the attacker with:
 
```bash
python laptop_b/attacker_signed.py --stolen-key
```
 
### 3. Run on two laptops
 
1. Set **Laptop A's IP address** in `config.py` → `LAPTOP_A_IP` on both machines.
2. Laptop A: `python laptop_a/detector_signed.py --eavesdrop <Laptop B IP>`, then `streamlit run laptop_a/dashboard.py`.
3. Laptop B: `python laptop_b/attacker_signed.py`.
 
Use the **same secret on both laptops** if you want a custom key:
 
```powershell
$env:GPS_AUTH_KEY = "my-own-secret"        # Windows PowerShell
export GPS_AUTH_KEY=my-own-secret          # Linux / macOS
```
 
| Service | Local address |
|---|---|
| Dashboard | http://localhost:8501/ |
| Detector UDP port (packets) | `5005` |
| Eavesdrop UDP port (attacker copy) | `5006` |
 
---
 
## 📊 Archived Results
 
Numbers come from the reports in [`results/`](results/) (100 randomized trials per attack and data source).
 
| Slow-drift attacks detected | Rules only | + Kalman | + ML arbiter |
|---|---|---|---|
| Simulated | 40 % | 80 % | **99 %** |
| GeoLife (real motion) | 46 % | 80 % | **93 %** |
| Phone (real GPS noise) | 41 % | 66 % | **83 %** |
 
- **Position jump:** GPS error ≈ **1,036 m** → navigation error ≈ **1.6 m** after switching to INS.
- **False alarms on real phone GPS noise:** **6.79 → 0.26 per 1,000 s** when the ML arbiter reviews Kalman alarms.
- **Signing:** forged and replayed packets are stopped in **100 %** of trials; stolen-key and meaconing attacks rely on the other layers.
- **ML arbiter:** XGBoost, 30 features, 436,439 labelled seconds, test AUC-PR ≈ **0.971**.
 
These are simulation and replay results, not guarantees of real RF performance.
 
## 🧪 Verification
 
```bash
python -m unittest discover -s tests          # unit tests
python evaluation/run_trials.py               # randomized synthetic study  → results/latest
python evaluation/run_auth.py                 # signing vs. legacy GPS      → results/auth
```
 
### 🧠 Retrain the ML arbiter (optional)
 
```bash
python ml/generate_data.py                    # builds data_ml/train_data.npz
python ml/train.py --model xgb                # trains and calibrates thresholds
```
 
### 🌍 Real-Data Replay (optional)
 
Raw datasets are **not** included because of size and licensing. Download them and arrange them as:
 
```text
datasets/
├── geolife/Data/<user>/Trajectory/*.plt
└── smartphone_decimeter/
    ├── baseline_locations_train.csv  (and _test.csv)
    └── {train,test}/<collection>/<phone>/<phone>_GnssLog.txt, <phone>_derived.csv
```
 
Then:
 
```bash
python replay/inspect_datasets.py             # optional: inspect noise and coverage
python replay/build_cache.py                  # creates cache/*.pkl
python evaluation/run_replay.py               # → results/replay
```
 
Set `GPS_DATASETS=/path/to/datasets` if you keep the data elsewhere.
 
---
 
## 🔐 Responsible Use & Security
 
- **No RF:** the attacker console sends only application-level UDP messages. **Never** transmit real GNSS jamming or spoofing signals — it is illegal in most countries and dangerous to aviation and emergency services.
- **Run on a network you control:** use your own machine or an isolated LAN.
- **Keys:** the default demonstration key is public. Set `GPS_AUTH_KEY` yourself and never commit `.env` files or real keys.
- **Loopback by default:** the dashboard and detector are demo tools, not a hardened, authenticated service.
 
## ⚠️ Known Limitations
 
- The system tests **data-level** attacks; it is not validated against real RF spoofers or jammers.
- Slow drift on noisy real-world GPS is still the hardest case (83 % detection on phone data).
- Meaconing and stolen-key attacks pass signature checks by design and depend on the consistency layers.
- The ML arbiter is trained on simulated, GeoLife and phone-derived scenarios; behaviour on unseen vehicles or environments may differ.
- Detection thresholds are tuned for the included scenarios and may need recalibration elsewhere.
 
## 🗺️ Potential Improvements
 
- [ ] Test with a real GNSS receiver and IMU on a moving vehicle.
- [ ] Add Galileo OSNMA or other authenticated GNSS data.
- [ ] Key rotation and per-device keys to limit the damage of a stolen key.
- [ ] More evidence: multi-antenna checks and C/N0 / AGC features in the ML arbiter.
- [ ] Automatic response connected to a vehicle controller.
- [ ] Pinned dependency versions and a CI workflow running the unit tests.
 
## 📚 References
 
1. M. L. Psiaki and T. E. Humphreys, "GNSS Spoofing and Detection," *Proceedings of the IEEE*, 2016.
2. A. Shafique, A. Mehmood and M. Elhadef, "Detecting Signal Spoofing Attack in UAVs Using Machine Learning Models," *IEEE Access*, 2021.
3. Y. Zhang et al., "Detection-Aware Delayed Multi-Sensor Fusion for UAV GNSS Spoofing Mitigation," *Sensors*, 2026.
4. F. Abdullayeva and O. Valikhanli, "Multimodal deep neural network for UAV GPS jamming attack detection," *Cyber Security and Applications*, 2025.
5. T. Chen and C. Guestrin, "XGBoost: A Scalable Tree Boosting System," *KDD*, 2016.
6. H. Krawczyk, M. Bellare and R. Canetti, "HMAC: Keyed-Hashing for Message Authentication," RFC 2104, 1997.
 
## 🤝 Contributing
 
Suggestions and improvements are welcome. Please keep the data-level, no-RF design in mind and include tests for changes to authentication, detection logic or the attacker console.
 
## 📄 License
 
No license is declared yet. To let others use or redistribute the code, add a `LICENSE` file (for example MIT) and update this section. Datasets keep their own licences.
 
---
 
<div align="center">
 
**GPS Spoofing & Jamming Detection — signed packets, layered detection, and a live view of every attack.**
 
*Built for learning and experimentation, entirely in software.*
 
</div>