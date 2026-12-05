# heritage-3d-grok

**Non-destructive 3D cultural-heritage tool converter powered by the xAI Grok Responses API.**

Upload a public cultural-heritage 3D scan (`.3mf`, `.stl`, or `.obj`) and generate a 3D-printable **socket / cradle practical stand** (e.g., phone stand, pen holder, reading stand, desk tray) **without ever remeshing, boolean-cutting, rescaling, or mutating the original artifact geometry**.

Built on Windows in Python with Flask, `trimesh`, and `openai` SDK pointing at `https://api.x.ai/v1` (`grok-4.6`).

## Why Non-Destructive?

Public cultural-heritage 3D archives allow creative reuse while discouraging distortion of original national treasures. Instead of carving holes directly into a scanned statue or royal throne, `heritage-3d-grok`:

1. **Freezes & SHA-256 hashes** the uploaded mesh (`ingest.py`) and re-verifies hashes before and after conversion (`convert.py`) — throwing immediately if the source or frozen original ever changes.
2. **Inspects bounding dimensions, face/vertex counts, and watertightness** (`inspect_mesh.py`).
3. **Synthesizes a parametric external socket/cradle base** (`stand_params.py`, `toolgen.py`, `threemf.py`) that holds the untouched original mesh inside a multi-part `.3mf`.
4. **Calls xAI Grok (`grok-4.6`) via `client.responses.create`** (`grok_analysis.py`) to classify the heritage artifact from its measured geometry and recommend a concrete, non-destructive everyday use.
5. **Supports iterative conversational stand revision** (`revise.py`) — adjust stand height, pen slot, or phone-holder options while explicitly refusing edits that would alter the original artifact mesh.
6. **Optional MakerWorld export helper** (`makerworld.py`, `upload_makerworld.py`) for draft publishing with explicit user token (`MAKERWORLD_TOKEN`) or local browser flow.

## Architecture

```text
Upload (.3mf / .stl / .obj, <= 80 MB)
  ├── ingest.py         -> Freeze original + SHA-256 verification lock
  ├── inspect_mesh.py   -> Face/vertex count, extents (mm), artifact heuristic
  ├── stand_params.py   -> Parametric socket/cradle defaults
  ├── toolgen.py        -> Generate external practical base (no edits to relic mesh)
  ├── threemf.py        -> Package untouched original + generated stand as .3mf
  ├── grok_analysis.py  -> xAI Responses API (grok-4.6) artifact analysis & use-case proposal
  └── revise.py         -> Guarded conversational parameter updates (height / pen / phone)
```

## Quick Start

```bash
python -m venv .venv
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Set your xAI API key (optional — geometry conversion works completely offline; Grok analysis activates when `XAI_API_KEY` is provided):

```powershell
copy .env.example .env
$env:XAI_API_KEY = "xai-your-api-key"
python app.py
```

Then open `http://127.0.0.1:5000` in your browser (or launch `start.cmd` on Windows).

### Environment Variables

| Variable | Required | Default | Description |
|---|---|---|---|
| `XAI_API_KEY` | Optional | — | Standard xAI API key for Grok artifact analysis |
| `XAI_MODEL` | Optional | `grok-4.6` | Override Grok model name |
| `XAI_BASE_URL` | Optional | `https://api.x.ai/v1` | Override xAI API base URL |
| `MAKERWORLD_TOKEN` | Optional | — | Bearer token when exporting drafts via CLI/UI |

## Testing

```bash
pytest
```

The test suite covers:
- **Geometry preservation invariants** (`tests/test_convert_preserve.py`) verifying original mesh SHA-256 and vertex/face preservation
- **xAI API resolution & live integration gate** (`tests/test_grok_analysis.py`, skips live call when `XAI_API_KEY` is unset)
- **Flask REST endpoints, async job progress, JSON error handling, and revision guards** (`test_server_convert.py`, `test_progress.py`, `test_api_json_errors.py`, `test_revise.py`, `test_revise_api.py`)
- **MakerWorld payload packaging** (`test_makerworld.py`)

> Note: Large public cultural-heritage `.3mf` scan files are excluded from Git. `tests/test_heritage_file.py` automatically skips if local archive files are absent.

## License

MIT — see [LICENSE](LICENSE).
