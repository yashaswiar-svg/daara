# Dhaaga

A single-user local app for exploring the fabric visible in one saree photo. The ZIP includes the React source and compiled interface, FastAPI backend, OpenCV and optional GPU analysis, a 3D mannequin with four drapes, a Python MCP server, sample images and tests.

## Start here

Extract the entire ZIP before running anything. Use a writable folder and a recent desktop browser. Install [64-bit Python 3.12](https://www.python.org/downloads/) with pip and venv. Python 3.11 and 3.13 are also supported by the launcher. On Debian and Ubuntu you may need the matching python3-venv package.

| Computer | Start the studio |
| --- | --- |
| Windows | Double-click `start-windows.bat` in the extracted folder. |
| macOS or Linux | Open a terminal in the extracted folder and run `sh start-macos-linux.sh`. |
| Any system with Python 3.12 on PATH | Run `python launch.py` in this folder. |

The first run creates a private `.venv` and downloads dependencies. Allow several minutes. The browser opens at [the local studio](http://127.0.0.1:8000/). Keep the terminal running. Press Ctrl+C to stop it. Subsequent local sessions can work offline. No GPU, Node.js, database or cloud key is required for local analysis.

## First walkthrough

1. Click **Flat lay** to analyse the included woven sample. **Worn** uses a render of the mannequin. You can also drag in a JPG, PNG or WebP of your own. Pick **Worn** or **Flat lay** manually if the automatic layout is wrong.
2. Open **Border**. Check the highlighted position on the original. Use **Adjust** to drag a new rectangle, move the selection, resize the lower-right corner or enter pixel values. Save the crop. The original upload remains intact.
3. Check **Pallu**, **Body pattern**, **Fabric texture** and **Embroidery / zari**. Choose **Not visible** for absent or obscured parts. Open a hidden tile to restore it by selecting a new region. **Confirm area** records your review.
4. Ask the studio assistant “Show the border with more clarity”, “Show pallu” or “Try Gujarati drape”. **Clarity** creates a separate sharpened copy. It cannot recover detail absent from the photo.
5. **Download ZIP** saves the full oriented photo, visible crops as PNGs and a JSON manifest with the exact pixel rectangles. Use **Original** for the file exactly as uploaded, including its metadata. Download sharpened variants individually.
6. **Try on in 3D** opens automatically after analysing a new upload or product link when a body crop is found; **Photo studio** returns to crop review. The assistant also accepts “Show in 3D”, “3d view” or “Try on”. It uses the body, border and pallu crops. A visible body crop is required. Choose Nivi, Gujarati Seedha palla, Bengali Atpoure-inspired or Maharashtrian Nauvari-inspired. Drag, zoom, use 360°, select fabric labels, or move the height, bust, waist, hip, shoulder and sleeve sliders (cm or inches). **Download model** exports a GLB with the selected drape and photo-based textures at default measurements; **Fitted GLB** exports the same drape with the current slider measurements (illustrative mesh deformation).
7. **Try a portrait** optionally samples one front-facing face. Test with `samples/Portrait.png`. Use your own clear photo with good lighting and no occlusion. The app aligns facial colours on the existing head. Changes to the face, skin tone or measurements are for preview only. Leaving the viewer or switching drape clears the portrait.
8. Return to **Photo studio** to adjust a crop. The next preview uses the saved change. **Saved** lists photos on this computer and lets you remove them.

## How to get useful results

Photograph the saree spread out in even light, with its border and decorative end clearly separated. Use the largest sharp image you have. Avoid hands, hair, shop text and other garments in sampled areas. The local detector favours the main fabric colour, repeated edges and dense ornament. A complex background, a folded article or a similar-coloured blouse can confuse it.

- **Local vision** uses OpenCV foreground estimation with LAB-seeded GrabCut refinement, per-image LAB colour clustering and texture and edge scoring. It proposes five rectangular detail areas even if part of the saree is missing. It also saves a transparent-background cutout (`foreground.png`, downloadable as **Cutout** or `/api/photos/{id}/mask`) with exact original RGB pixels inside the estimated silhouette. It has no trained saree-specific semantic model. Treat “Suggested” and “Check area” as prompts for review.
- **Optional pretrained models** run alongside the deterministic OpenCV path. This workspace has CUDA-enabled PyTorch (`torch 2.14.1+cu126`), `ultralytics 8.4.263` (`requirements-ml.txt`, with `opencv-python==4.12.0.88` pinned so `cv2.CascadeClassifier` remains available), and the official 7.07 MB `models/yolov8n-seg.pt` COCO weights. On a CUDA GPU, the `person` instance mask refines the foreground cutout on worn/portrait photos (reported as `person_guided: true` in `/api/photos/{id}` analysis); flat-lay analysis and the five rectangular crop suggestions stay on OpenCV + LAB scoring. These are generic COCO person weights, **not** saree-part trained, and no accuracy claim is made without labelled masks. Put saree-specific weights in `models/saree-yolo.pt` or set `DHAAGA_YOLO_WEIGHTS`, and optionally set `DHAAGA_SAM_WEIGHTS` or `models/sam2-tiny.pt`; YOLO labels matching `border`, `pallu`, `body`, `texture` or `work` then refine those regions. `/api/status` reports detected GPU hardware via PyTorch or `nvidia-smi`, weights paths and their kind. `launch.py` keeps PyTorch/Ultralytics caches under the parent `.cache` directory on the same drive.
- **Cloud vision** can optionally suggest bounding boxes or mark hidden parts. Both modes extract pixels directly from the photo. Orientation is corrected, supported embedded colour profiles are converted to sRGB, and transparency is flattened onto white. The whole view includes the original background. Neither mode invents hidden motifs or authenticates silk, gold, stitching or fibre composition.
- **3D fit** is an illustration. Crops are scaled and repeated to cover a preset mesh. If the border or pallu is hidden, its area uses the body fabric. Lighting, shading, procedural fold creases and perspective affect appearance. Shadows, skin or text inside a crop will repeat too. Adjust the selection if you see them. There is no size guarantee, full personal body reconstruction or generative design variation. Offline Blender 4.5.18 LTS bakes in `models/drapes/<style>.glb` (generated by `tools/blender_drape.py`) add cloth-settled variants for all four styles plus distinct parametric nine-yard Nauvari panels; `studio/tailor.py` validates them and falls back to the geometric `DRAPES` presets if absent or invalid. `docs/cloth-bake-report.md` records the parameters. These are static baked meshes, not runtime physics or verified draping instruction; regional practice varies.
- **Supported inputs** are a single still JPG, PNG or WebP up to 16 MiB and 24 megapixels. Each side must be 128–12,000 pixels. The two garment samples are synthetic. They demonstrate the workflow and cannot establish accuracy on real store photographs.

## Storage and optional connections

By default this is for personal use on one computer on loopback, with no login. Anyone with access to the local API or an authorised MCP client can read the saved photos. Images, derived outputs and manifests are kept in `data/` until deleted. A 3D preview creates a cached GLB for each drape. Set `DHAAGA_DATA` to a writable absolute directory to change storage. Uploads may use temporary system files. Portraits are processed locally and excluded from history, backups and GLB exports.

For a hosted instance, set `DHAAGA_PUBLIC=1` to require multi-user accounts, isolate each account's photos under `data/users/<owner>/`, and enable per-account quotas and request rate limits. Passwords use `hashlib.scrypt` and sessions use HttpOnly SameSite cookies or bearer tokens. See [deployment guide](docs/deployment.md) for allowed hosts, origins, TLS headers and reverse-proxy setup.

### Product links

1. Open **Product link** and paste a public HTTPS product page or direct JPG, PNG or WebP link. Choose **Find photos**. Try Amazon, Flipkart, Tata CLiQ, Myntra, Meesho, AJIO or another store. Access depends on each page and your connection; `docs/compatibility-report.md` records 22 real public URL checks across 10 stores (Amazon, Flipkart and Tata CLiQ tested working; others blocked or unreachable at check time).
2. Review the product name, brand, colour, fabric, SKU, price, MRP, discount, rating, availability, dimensions, weave and care details when available. These come only from the shop's public page data and are labelled as seller metadata, not independent verification. Check the colour and design in the photos, especially if the listing has multiple variants. Choose one of up to five images, then **Analyse this photo**. The studio uses the selected image at its downloaded resolution. It does not combine photos.
3. Check the crops and open **Try on in 3D**. Both the details page and the mannequin include a link back to the store. Check the latest price, availability and size there. The studio does not sign you in or place orders.
4. If a store hides photos, requires a login or blocks requests, choose **Upload photo & keep link**. If the suggestions show a different item, choose **Use my own photo**. Upload a photo you have permission to use. If a short link fails, paste the complete product address.

The importer reads standard public product data (JSON-LD, Open Graph, Twitter cards and common gallery attributes) through dedicated adapters for Myntra, Amazon, Flipkart, Meesho, AJIO, Tata CLiQ, Nykaa Fashion, Nalli, Kalyan Silks and Pothys, with a generic fallback. It uses no shopping credentials, cookies, store account APIs or browser scripts. Pages rendered only through JavaScript and temporary links may fail. The tests use simulated store responses and bundled sample photos. Retailer access is not guaranteed.

To record real compatibility checks, put public product URLs (one per line) in a local file and run `.venv/Scripts/python.exe tools/check_links.py --file links.txt --out docs/compatibility-report.md --json docs/compatibility-results.json`. This workspace includes 10 real live checks recorded in `docs/compatibility-report.md` and `docs/compatibility-results.json`: Amazon (2/2) and Flipkart (2/2) returned usable public photos and fields; Myntra (2) timed out; AJIO (2) and Nalli (2) returned sign-in/access restrictions; Meesho, Tata CLiQ, Nykaa Fashion, Kalyan Silks and Pothys are still `generic (live unverified)` with `live_tested: false`. `/api/status` reads the persisted results, and rerunning the tool replaces them honestly with your own checks. No credentials, cookies or CAPTCHA bypasses are used.

**Privacy.** Find photos contacts the shop, redirects and image servers from your computer. Only paste public links. The studio keeps at most three pending selections in memory for up to ten minutes. A successful import saves the chosen photo and product details locally, including the source URL with common product selectors retained. Other query parameters are removed, which may affect signed links or specific variants. Product details and this link also appear in downloaded manifests and any optional Firebase backup. Ordinary uploads work offline, independently of the importer.

**API.** Send a JSON object with `url` to `POST /api/links/preview` to obtain thumbnails and a temporary `ticket`. Send `ticket` and a zero-based `index` to `POST /api/import` to analyse a photo. To keep the product link with your own file, send `ticket` and `photo` as multipart fields to `POST /api/photos`. A single-step import with `url` instead of `ticket` is also supported. Omit `cloud` for local analysis.

### Optional AI region suggestions

Set `OPENAI_API_KEY` in the server environment before starting. Optionally set `DHAAGA_VISION_MODEL` to a Responses API model supporting image inputs and structured outputs. The default is `gpt-4.1-mini`. Select **Cloud vision** on the upload form for that upload. This sends a reduced JPEG including any visible people to OpenAI and can incur API charges. The server requests only coordinates and visibility flags with response storage disabled. The two built-in sample buttons always use local vision. Keep credentials out of the frontend and out of this ZIP.

### Optional private Firebase backup

1. Create a Firebase project with Firestore and a private Storage bucket. Set up a server-side service identity with access to these resources. Keep any credentials file outside this project.
2. After the first local launch, stop the studio. From this folder run `.venv/bin/python -m pip install -r requirements-firebase.txt` on macOS/Linux. On Windows run `.venv\Scripts\python.exe -m pip install -r requirements-firebase.txt`.
3. Set `GOOGLE_APPLICATION_CREDENTIALS` to the absolute credentials file path or use Application Default Credentials. Set `DHAAGA_BUCKET` to the exact bucket name without a gs:// prefix. Optionally set `DHAAGA_OWNER_ID` and `DHAAGA_OWNER_NAME`. These identify a single configured owner. They do not implement user authentication.
4. Start the app again from the same environment, open a result and click **Back up**. Confirm only for photos you want uploaded. Each backup writes the original file, including any metadata, and visible PNGs under `dhaaga/{owner}/{id}/v{revision}/`. Firestore stores the owner, crop information and private storage URIs at `dhaagaUsers/{owner}/sarees/{id}`. Revisions may leave old objects in Storage. Deleting a local photo leaves those backups in place. There is no automatic restore.

Set environment variables in your shell before launching. A .env file is not loaded automatically. Example for a setting that does not contain a secret, using PowerShell `$env:DHAAGA_PORT="8080"` or macOS/Linux `export DHAAGA_PORT=8080`.

## MCP and assistant

The built-in assistant uses a small command vocabulary and the registered `guide_view` MCP tool in the same Python process. It needs no login. To use the full tool set from a compatible AI assistant, configure a **stdio** server after the first installation. Replace both paths with absolute paths to your own extracted project. On Windows use `.venv/Scripts/python.exe` as the command. Forward slashes work in JSON paths.

```json
{
  "mcpServers": {
    "dhaaga": {
      "command": "/absolute/path/Dhaaga/.venv/bin/python",
      "args": ["/absolute/path/Dhaaga/mcp_server.py"]
    }
  }
}
```

If you changed the data directory, pass the same absolute `DHAAGA_DATA` to the client. The MCP server can operate without the web server. The HTTP links it returns require the app to be running. Allow only trusted clients. A connected external assistant may transmit returned images to its own service.

| Tool | What it does |
| --- | --- |
| `list_sarees` | List local photo IDs and names. |
| `analyse_saree` | Analyse a base64 image or the built-in flat or worn sample locally. |
| `import_product_link` | Fetch a public HTTPS page or photo and analyse it locally. Set `photo_number` from 1 to 5 to pick an available image. The default is 1. |
| `get_regions` | Get exact boxes, labels and review states for a photo ID. |
| `get_detail` | Return a PNG preview of a crop, optionally sharpened. |
| `prepare_try_on` | Build a GLB and return its local path and URL for `nivi`, `seedha`, `atpoure` or `nauvari`, with optional cm measurements. |
| `guide_view` | Resolve a detail or 3D view request to a structured command for a client. |

## Development and troubleshooting

- Use the launcher from the extracted folder. Opening the HTML directly will not start FastAPI.
- To install manually, run `python -m venv .venv`, activate it with `source .venv/bin/activate` or `.venv\Scripts\activate.bat` in Windows Command Prompt, then run `python -m pip install -r requirements.txt` and `python start.py`.
- If port 8000 is busy, set `DHAAGA_PORT` as described above. For a terminal-only launch use `python launch.py --no-browser`. To run setup only use `python launch.py --setup-only`. To repeat the installation use `python launch.py --install`.
- With the environment active, run `python -m unittest discover -s tests -v`. The suite uses a temporary data folder and simulates network responses. The Firebase test is skipped without its optional SDK. The tests include real MCP stdio communication, image comparisons and GLB reads.
- The prebuilt React UI is in `frontend/build/`. To rebuild after changing `frontend/src/`, use Node.js 22 or 24 and run `npm ci` then `npm run build` inside `frontend/`. The embedded Three.js viewer, mannequin and software fallback live in `frontend/public/stage/` and are served directly.
- `studio/app.py` handles HTTP, request-safe logging and validation, `vision.py` proposes crops and cutouts, `segmentation.py` handles GrabCut refinement and optional GPU/YOLO adapters, `store.py` manages local photos and revision-safe redetect, `tailor.py` assembles textures, drapes and fitted GLB exports, `tools.py` implements MCP, `providers/`, `products.py` and `webfetch.py` handle shop links and `integrations.py` handles optional cloud services. Interactive API documentation is available at [local API docs](http://127.0.0.1:8000/api/docs) on the default port.
- Measure wall-clock analysis time on real photos with `.venv/Scripts/python.exe tools/benchmark_vision.py photo1.jpg photo2.png`. To compute real IoU/Dice/precision/recall, supply human-verified PNG masks with `--truth-dir <dir>` (`<image-stem>-mask.png`) or repeated `--mask` arguments. The tool never invents accuracy numbers; `docs/evaluation-report.md` is a self-regression baseline against `docs/regression-baseline/` and is explicitly not an accuracy claim. Measured on the bundled samples with RTX 3060 CUDA + `yolov8n-seg.pt`: mean 0.789 s per image (`docs/benchmark-gpu.json`).
- Optional Blender 4.5.18 LTS (outside the repo on `E:\Dhaaga-Saree-Studio\tools\blender\blender-4.5.18-windows-x64\blender.exe`, SHA-256 verified): rebake `models/drapes/*.glb` with `blender.exe -b --python tools/blender_drape.py -- --out-dir models/drapes --frames 20 --blend 0.55`; or relax a single GLB with `tools/blender_cloth.py`. See `docs/cloth-bake-report.md`.
- Public multi-user deployment: set `DHAAGA_PUBLIC=1` and follow `docs/deployment.md`. Loopback remains the default; `tests/test_deployment.py` checks host/origin enforcement, account isolation, quotas and rate limits.

## Credits and references

The bundled mannequin uses adapted MakeHuman core geometry for the head, eyes and arms. The saree, procedural fabric patterns, accessories and preview layout are part of Dhaaga. The garment presets illustrate a left-shoulder back pallu (Nivi), a right-shoulder front pallu (Gujarati Seedha-inspired), a left-shoulder front fan (Atpoure-inspired) and a pleated diagonal sash (Nauvari-inspired). Regional draping practice varies.

- [MakeHuman core asset licensing](https://static.makehumancommunity.org/about/license.html)
- [The Sari Series, Seedha Palla from Gujarat](https://artsandculture.google.com/asset/no-31-seedha-palla-drape-gujarat-india/SAGgzhLhr7WHpA)
- [OpenAI image inputs](https://developers.openai.com/api/docs/guides/images-vision) and [structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs)
- [Firebase Admin Storage](https://firebase.google.com/docs/storage/admin/start) and [Cloud Firestore](https://firebase.google.com/docs/firestore/manage-data/add-data)

React, React DOM, Scheduler and Lucide notices are in `docs/licenses/`. Three.js, Lucide, DM Sans and Cormorant Garamond notices accompany the local assets in `frontend/public/stage/lib/`.

