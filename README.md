# Recovr · Lost & Found Smart System

Recovr compares photos of lost and found objects and privately notifies the person who reported a loss. A match report shows which colors, local details and visual features contributed to the score.

[Quick start](#quick-start) · [Try a match](#try-a-match) · [Computer vision](#computer-vision) · [Database](#database) · [Tests](#tests)

## How it works

1. **New report** — Choose Lost or Found. Enter a title, category, color, location, campus zone, date and contact. Upload a photo or use **Take photo** to capture and preview one.
2. **My reports** — Review your own reports, edit details, resolve an item or delete a report. **View rapport** shows the original photo, isolated object, dominant colors and ORB points.
3. **Notifications** — When another account reports a likely match, the person who lost the item sees the finder's display name, contact and match score. Higher scores appear first.
4. **View rapport** — Open a match to inspect the comparison and print it or save it as a PDF. The finder’s object appears as a silhouette in its dominant color. Their original photo stays private.

**Contact sharing is automatic for matching found reports.** Choose a contact you are comfortable sharing. A high score indicates visual similarity. Verify distinguishing details before handing over an item.

## Quick start

Use Python 3.11 and run commands from the directory containing `app/`. The base installation uses OpenCV and requires no model downloads.

### Windows · PowerShell

```powershell
git clone https://github.com/hamzamazikaze/Lost-Found-Smart-System.git
Set-Location Lost-Found-Smart-System
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8083
```

### macOS and Linux

```bash
git clone https://github.com/hamzamazikaze/Lost-Found-Smart-System.git
cd Lost-Found-Smart-System
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8083
```

Open [Recovr](http://127.0.0.1:8083/), [interactive API docs](http://127.0.0.1:8083/docs) or the [health check](http://127.0.0.1:8083/api/health). The app creates its database and upload directory on first launch.

### Enable U²-Net and DINOv2

Stop the server with **Ctrl+C**. In the same environment, install the optional dependencies and download the pretrained weights once.

```bash
python -m pip install -r requirements-dino.txt
python -c "from huggingface_hub import snapshot_download; snapshot_download('facebook/dinov2-small', allow_patterns=['config.json','preprocessor_config.json','model.safetensors'])"
python -c "from pathlib import Path; from urllib.request import urlretrieve; p=Path('work/models/u2netp.onnx'); p.parent.mkdir(parents=True, exist_ok=True); urlretrieve('https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2netp.onnx', p)"
python -c "import hashlib, pathlib; print(hashlib.sha256(pathlib.Path('work/models/u2netp.onnx').read_bytes()).hexdigest())"
```

Check that the U²-Net file has SHA-256 digest `309c8469258dda742793dce0ebea8e6dd393174f89934733ecc8b14c76f4ddd8`. Restart with the same Uvicorn command. Both models run locally. Recovr uses pretrained weights for inference. This repository contains no custom training pipeline.

## Try a match

Use two browser profiles so that each account has its own session.

- In profile A, create an account and report a **Lost** item. Use a clear photo of a distinctive object.
- In profile B, create a different account and report the same object as **Found**. For a first test, use the same photo, category and date with a test contact.
- Return to profile A and open **Notifications**. The page checks for updates every 20 seconds while visible. Open **View rapport** to inspect the score.
- Repeat with a different angle or background. Resolve the report to remove it from active notifications.

If the camera is blocked, allow camera access in the browser or use **Upload photo**. Use localhost or HTTPS for live camera access. The interface uses a single column up to 430 pixels wide on both phones and computers.

## Architecture

```mermaid
flowchart TD
    UI["Jinja2 · HTML · CSS · JavaScript"] --> API["FastAPI"]
    API --> DB[("SQLite or PostgreSQL")]
    API --> Files["Local uploads or private Supabase Storage"]
    API --> Mask["U²-Net or Otsu segmentation"]
    Mask --> CV["OpenCV · HSV · average hash · ORB + RANSAC"]
    Mask --> DINO["Optional DINOv2 embeddings"]
    CV --> Match["Visual score and metadata bonuses"]
    DINO --> Match
    DB -->|Open candidates| Match
    Match -->|Accepted pairs and scores| DB
    DB -->|Private notifications| API
    API --> UI
```

FastAPI calls the vision modules in the same Python application. The [API routes](app/api.py) check ownership, the [repository](app/repository.py) handles SQL, and the [report renderer](app/services/report.py) builds the visual explanation.

## Computer vision

[Segmentation](app/services/segmentation.py) isolates the largest valid foreground component. U²-Net Small predicts a mask. Otsu thresholding provides a fallback when the model is missing or the mask is unusable. The foreground may be wrong in cluttered scenes. Check **Objet isolé** in the report.

The [matcher](app/services/matcher.py) combines four signals.

| Signal | What it compares | Hybrid weight | OpenCV only |
|---|---|---:|---:|
| [DINOv2 Small](app/services/dino.py) | Cosine similarity of normalized 384-dimensional embeddings | 55% | — |
| ORB + RANSAC | Local details consistent with a geometric transformation | 22.5% | 50% |
| Color | Masked HSV correlation and hue–saturation overlap | 11.25% | 25% |
| Average hash | Relative brightness patterns in an 8 × 8 grid | 11.25% | 25% |

ORB uses Hamming distance, a 0.75 ratio test and reciprocal matches. RANSAC estimates a partial affine transformation with a four-pixel tolerance. Geometric support requires at least eight inliers and a 40% inlier ratio. In hybrid mode, fewer than eight reciprocal pairs exclude ORB and redistribute its weight proportionally.

[Candidate ranking](app/services/search.py) considers up to 100 recent open reports of the opposite type and skips the same account. The score gains 8 points for the same category, 5 for the same specified zone and 4 for the same date, capped at 100%. The default threshold is 42%. A DINOv2 similarity below 0.60 also requires geometric support.

These thresholds are initial heuristics. A similarity score is neither a probability of ownership nor a measured accuracy rate. Visually identical products can produce false matches.

### Inspect a comparison locally

```bash
python inspect_match.py --photos lost.jpg found.jpg
python inspect_match.py --list
```

Use `python inspect_match.py --ids LOST_ID FOUND_ID` with two IDs from the list to include metadata. Without arguments, the tool uses the latest open report of each type. Open `work/vision/comparison.html` for the visual report or `work/vision/features.json` for the vectors and point coordinates. Both files are overwritten on each run. Keep them private because the local diagnostic includes both original images and their features.

## Database

The [schema](app/db.py) uses four tables.

| Table | Stored data |
|---|---|
| `users` | Unique email, display name, salted PBKDF2-HMAC-SHA256 password hash and creation time |
| `sessions` | Hashed session token, user ID and expiry |
| `items` | Owner ID, lost/found type, report details, contact, sharing flag, image references and status |
| `notifications` | Lost ID, found ID and match score. The ID pair is the primary key. |

The database stores image references. Uploaded files live separately. The process caches up to 128 image signatures in memory. Notifications store the score at matching time, while the comparison report recalculates it on opening.

| Setting | Default or purpose |
|---|---|
| `LOSTFOUND_DB_PATH` | `data/lost_found.db` in the project |
| `LOSTFOUND_UPLOAD_DIR` | `data/uploads/` in the project |
| `DATABASE_URL` | Optional PostgreSQL connection, takes precedence over SQLite |
| `LOSTFOUND_MATCH_THRESHOLD` | `0.42` |
| `LOSTFOUND_DINO` | Set to `off` to disable DINOv2 |
| `LOSTFOUND_SESSION_DAYS` | `7` |
| `LOSTFOUND_COOKIE_SECURE` | Set to `true` for HTTPS deployments |

Back up the database and uploads together. A session expiring does not delete an account. The optional [Windows sharing launcher](share.py) expects an existing `%LOCALAPPDATA%\RecovrShared\shared.db`, separate uploads and a sibling `.venv-dino` environment for the command file. It backs up the database before starting a temporary Cloudflare tunnel. The local quick start works independently of that launcher.

## API and tests

The app exposes routes under both `/api` and `/api/v1`. Sign in before accessing reports. Creation uses multipart form data with a required photo and contact.

| Method | Route | Purpose |
|---|---|---|
| POST | `/api/auth/signup`, `/api/auth/login`, `/api/auth/logout` | Manage the session |
| POST | `/api/items` | Save a report and run matching |
| GET | `/api/items/mine` | List your reports |
| PATCH / DELETE | `/api/items/{id}` | Edit or remove your report |
| GET | `/api/notifications` | Read active matches and finder contacts |
| GET | `/api/items/{id}/report` | Inspect your item or add `?found_id=...` for an authorized match |

### Tests

```bash
python -m pip install -e ".[dev]"
python -m pytest -q
```

The [tests](tests/) use temporary databases and generated images to check login persistence, report privacy, notification delivery, foreground masking and matching behavior.
