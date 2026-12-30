import React, { useEffect, useState, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  ScanLine,
  Upload,
  Link2,
  ArrowRight,
  Box,
  Images,
  Archive,
  Download,
  ArrowLeft,
  Trash2,
  ChevronRight,
  Check,
  EyeOff,
  Plus,
  Scissors,
  MoveUpRight,
  X,
  SlidersHorizontal,
  FolderOpen,
  Sparkles,
  CloudUpload,
  Scan,
  LoaderCircle,
  Rotate3d,
  Expand,
  Info,
  Sun,
  Moon,
  User,
  CheckCircle2,
  Heart,
  Zap,
  Gem,
  Eye,
  History,
  Play,
  Calendar,
  ChevronLeft,
} from "lucide-react";
import "./style.css";
import "./product.css";
import "./design.css";
import "./sv-theme.css";

function LotusLogo() {
  return (
    <svg viewBox="0 0 48 40" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M24 5c-4 6-6 12-6 18 0 4 2.7 8 6 10 3.3-2 6-6 6-10 0-6-2-12-6-18Z" />
      <path d="M18 23c-5-2-9-6-11-11 6 1 11 4 14 9" />
      <path d="M30 23c5-2 9-6 11-11-6 1-11 4-14 9" />
      <path d="M14 27c-5 0-9-1-12-4 3 6 9 10 17 10h10c8 0 14-4 17-10-3 3-7 4-12 4" />
      <circle cx="24" cy="21" r="1.8" fill="currentColor" stroke="none" />
    </svg>
  );
}

function FloralDecor() {
  return (
    <>
      <svg className="sv-floral-accent sv-floral-tl" viewBox="0 0 160 180" fill="none" stroke="currentColor" strokeWidth="1.2" aria-hidden="true">
        <path d="M18 165c8-45 30-95 78-135" />
        <path d="M40 120c-16-12-20-28-14-42 15 4 24 16 20 34" />
        <path d="M58 84c18-6 34-2 44 10-12 10-29 10-42-2" />
        <path d="M78 52c-12-16-12-32-2-44 12 8 18 22 10 38" />
        <path d="M26 142c16 2 28 10 34 22-16 4-28-2-36-16" />
      </svg>
      <svg className="sv-floral-accent sv-floral-br" viewBox="0 0 180 180" fill="none" stroke="currentColor" strokeWidth="1.2" aria-hidden="true">
        <path d="M162 15c-8 45-30 95-78 135" />
        <path d="M140 60c16 12 20 28 14 42-15-4-24-16-20-34" />
        <path d="M122 96c-18 6-34 2-44-10 12-10 29-10 42 2" />
        <path d="M102 128c12 16 12 32 2 44-12-8-18-22-10-38" />
      </svg>
    </>
  );
}

function HomePage({ onUpload, onDemo, onNavigate }) {
  return (
    <main className="sv-home">
      <section className="sv-home-copy">
        <div className="sv-pill">
          <Sparkles size={14} /> Tradition Meets Technology
        </div>
        <h1>
          Discover the
          <br />
          Beauty of <span>Your Saree</span>
        </h1>
        <p>
          Upload, detect and explore saree patterns, zari work and borders with
          real local vision analysis and interactive 3D draping.
        </p>
        <div className="sv-home-cta">
          <button className="sv-btn-primary" onClick={onUpload}>
            <Upload size={18} />
            Upload Saree
            <ArrowRight size={17} />
          </button>
          <button className="sv-btn-outline" onClick={onDemo}>
            <Play size={16} />
            Watch Demo
          </button>
        </div>
        <div className="sv-features">
          <button className="sv-feat-card" onClick={onUpload}>
            <span className="sv-feat-icon"><Gem size={20} /></span>
            Pattern Detection
          </button>
          <button className="sv-feat-card" onClick={onDemo}>
            <span className="sv-feat-icon"><Zap size={20} /></span>
            Border Analysis
          </button>
          <button className="sv-feat-card" onClick={() => onNavigate("about")}>
            <span className="sv-feat-icon"><Heart size={20} /></span>
            Elegant Insights
          </button>
        </div>
      </section>
      <section className="sv-home-visual">
        <div className="sv-home-photo-wrap">
          <img
            className="sv-home-photo"
            src="/ui/hero-family.jpg"
            alt="Four Indian women from different generations wearing traditional silk sarees with gold zari borders"
          />
          <div className="sv-wave-bottom" />
        </div>
      </section>
    </main>
  );
}

function AboutPage({ onUpload, onViewer }) {
  return (
    <main className="content">
      <div className="sv-history-head">
        <div>
          <div className="sv-pill">About SareeVision · Dhaaga</div>
          <h2 style={{ marginTop: "10px", color: "var(--sv-primary)" }}>
            Heritage Craft Meets Precision Analysis
          </h2>
          <p className="tip" style={{ maxWidth: "680px" }}>
            SareeVision inspects real pixels from your uploaded saree photo using local OpenCV segmentation, colour clustering, zari extraction, and a rotatable 360° 3D drape studio. No fake confidence scores or cloud lock-in.
          </p>
        </div>
        <div style={{ display: "flex", gap: "10px", flexWrap: "wrap" }}>
          <button className="sv-btn-primary" onClick={onUpload}>
            <Upload size={17} /> Detect a Saree
          </button>
          <button className="sv-btn-outline" onClick={onViewer}>
            <Box size={17} /> Open 3D Viewer
          </button>
        </div>
      </div>
      <div className="sv-about-grid">
        <div className="sv-about-card">
          <h3>Real Detection Only</h3>
          <p>
            Extracts exact border, pallu, body, texture, and embroidery crops with editable pixel rectangles. States honestly reflect <em>Suggested</em>, <em>Check area</em>, or <em>Reviewed</em> rather than invented percentages.
          </p>
        </div>
        <div className="sv-about-card">
          <h3>360° Interactive Draping</h3>
          <p>
            Rotate freely through Front (0°), Left (90°), Back (180°), and Right (270°). Includes 15 regional drapes, 12 fabric presets, zari shimmer mapping, custom reconstructed GLB import, and PNG/GLB exports.
          </p>
        </div>
        <div className="sv-about-card">
          <h3>Private &amp; Local-First</h3>
          <p>
            Uploaded images and detection history remain on your computer in local storage until you delete them. Paid cloud AI endpoints remain strictly opt-in and disabled by default.
          </p>
        </div>
      </div>
    </main>
  );
}
import { ProductCard, LinkPreview } from "./Product";
import { Design } from "./Design.jsx";
import { api, post } from "./api.js";
const path = (d) => "photos/" + d.id;
const src = (d, k, c = false) =>
  "/api/" + path(d) + "/image/" + k + "?v=" + d.revision + "&clarity=" + c;
const clean = (s) =>
  s.replace(/\.(jpg|jpeg|png|webp)$/i, "").replaceAll("_", " ");
const states = {
  source: "Source",
  confirmed: "Reviewed",
  suggested: "Suggested",
  hidden: "Hidden",
  check: "Check area",
};
const CSSBox = ([x, y, w, h], d) => ({
  left: (x / d.width) * 100 + "%",
  top: (y / d.height) * 100 + "%",
  width: (w / d.width) * 100 + "%",
  height: (h / d.height) * 100 + "%",
});
function Modal({ close, children }) {
  const ref = useRef();
  useEffect(() => {
    const el = ref.current;
    el.showModal();
    return () => el.close();
  }, []);
  return (
    <dialog
      ref={ref}
      onCancel={close}
      onClick={(e) => {
        if (e.target === ref.current) close();
      }}
    >
      <div className="modal">{children}</div>
    </dialog>
  );
}
function NewPhoto({ start, run, cfg, viewer }) {
  const [link, tab] = useState(false),
    [cloud, setCloud] = useState(false),
    [layout, mode] = useState("auto"),
    [hover, over] = useState(false),
    [address, setAddress] = useState(""),
    [preview, setPreview] = useState(null),
    [choice, setChoice] = useState(0);
  const input = useRef();
  function upload(file) {
    if (!file) return;
    run("Finding fabric details", async () => {
      if (file.size > 16 * 1024 * 1024)
        throw Error("Choose a file up to 16 MB.");
      const fd = new FormData();
      fd.append("photo", file);
      fd.append("layout", layout);
      fd.append("cloud", cloud);
      if (link && preview) fd.append("ticket", preview.ticket);
      start(await api("photos", { method: "POST", body: fd }));
    });
  }
  function submit(e) {
    e.preventDefault();
    run("Looking for product photos", async () => {
      const next = await api("links/preview", post({ url: address.trim() }));
      setChoice(0);
      setPreview(next);
      window.scrollTo(0, 0);
    });
  }
  function analyse() {
    run("Finding fabric details", async () =>
      start(
        await api(
          "import",
          post({ ticket: preview.ticket, index: choice, layout, cloud }),
        ),
      ),
    );
  }
  const settings = (
    <>
      {" "}
      <input
        type="file"
        hidden
        ref={input}
        accept="image/png,image/jpeg,image/webp"
        onChange={(e) => {
          upload(e.target.files[0]);
          e.target.value = "";
        }}
      />
      <div className="options">
        <label>
          <SlidersHorizontal />
          Photo layout{" "}
          <select value={layout} onChange={(e) => mode(e.target.value)}>
            <option value="auto">Auto</option>
            <option value="flat">Flat lay</option>
            <option value="worn">Worn</option>
          </select>
        </label>
        {cfg.vision ? (
          <label>
            <input
              type="checkbox"
              checked={cloud}
              onChange={(e) => setCloud(e.target.checked)}
            />
            Cloud vision
          </label>
        ) : (
          <small>Local analysis</small>
        )}
      </div>
      {cloud && (
        <p className="warn">
          A reduced copy will be sent to OpenAI for analysis. API charges may
          apply.
        </p>
      )}
    </>
  );
  if (link && preview)
    return (
      <LinkPreview
        data={preview}
        choice={choice}
        onChoose={setChoice}
        back={() => {
          setPreview(null);
          window.scrollTo(0, 0);
        }}
        attach={() => input.current.click()}
        analyse={analyse}
      >
        {settings}
      </LinkPreview>
    );
  return (
    <main
      className="sv-upload-page"
      onPaste={(e) => {
        const items = e.clipboardData?.items || [];
        for (const item of items) {
          if (item.type && item.type.startsWith("image/")) {
            const f = item.getAsFile();
            if (f) {
              e.preventDefault();
              upload(f);
            }
            break;
          }
        }
      }}
    >
      <img className="sv-corner-drape" src="/ui/corner-saree.jpg" alt="" aria-hidden="true" />
      <section className="sv-upload-copy">
        <div className="sv-pill">Upload &amp; Analyze</div>
        <h1>
          Upload
          <br />
          Your Saree
        </h1>
        <p>
          Let local vision detect the patterns, borders, pallu and zari work for you.
        </p>
        <ul className="sv-checklist">
          <li><CheckCircle2 /> Drag &amp; Drop Image</li>
          <li><CheckCircle2 /> Get Instant Results</li>
          <li><CheckCircle2 /> Explore Details &amp; 3D</li>
        </ul>
      </section>
      <section className="sv-upload-panel">
        <div
          className={"sv-drop-card " + (hover ? "hover" : "")}
          onDragOver={(e) => {
            e.preventDefault();
            over(true);
          }}
          onDragLeave={() => over(false)}
          onDrop={(e) => {
            e.preventDefault();
            over(false);
            upload(e.dataTransfer.files[0]);
          }}
        >
          <span className="sv-drop-icon">
            <CloudUpload />
          </span>
          <div>
            <strong>Drag &amp; Drop your saree image here</strong>
            <div style={{ color: "var(--sv-muted)", marginTop: "4px", fontSize: "0.92rem" }}>or</div>
          </div>
          <button
            className="sv-btn-primary"
            type="button"
            onClick={() => input.current.click()}
          >
            <FolderOpen size={17} />
            Browse Files
          </button>
          <small>Supports: JPG, PNG, WEBP · Max size: 16MB (also supports Ctrl+V paste)</small>
        </div>

        <div className="sv-divider">or</div>

        <div style={{ display: "flex", gap: "12px", justifyContent: "center", flexWrap: "wrap" }}>
          <button
            className="sv-btn-rose"
            type="button"
            onClick={() =>
              run("Finding fabric details", async () =>
                start(await api("sample/flat", { method: "POST" })),
              )
            }
          >
            <Images size={17} />
            Try Sample Image
          </button>
          <button
            className="sv-btn-outline"
            type="button"
            onClick={() =>
              run("Finding fabric details", async () =>
                start(await api("sample/worn", { method: "POST" })),
              )
            }
          >
            <Rotate3d size={17} />
            Try Worn Sample
          </button>
        </div>

        <div className="sv-upload-extras">
          <div className="tabs" role="group" aria-label="Photo source" style={{ marginTop: 0 }}>
            <button aria-pressed={!link} onClick={() => tab(false)}>
              <Upload size={15} />
              Upload settings
            </button>
            <button aria-pressed={link} onClick={() => tab(true)}>
              <Link2 size={15} />
              Import from product link
            </button>
          </div>
          {link ? (
            <form className="import" onSubmit={submit}>
              <label>
                Product or image link
                <input
                  name="url"
                  type="url"
                  required
                  placeholder="https://…"
                  maxLength={4096}
                  value={address}
                  onChange={(e) => setAddress(e.target.value)}
                  autoCapitalize="none"
                  spellCheck={false}
                />
              </label>
              <p>
                Try a public HTTPS link from Myntra, Amazon, Flipkart, Meesho,
                AJIO or another store. If photos are blocked, you can upload one
                and keep the link.
              </p>
              <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
                <button className="primary" type="submit">
                  Find photos
                  <ArrowRight />
                </button>
                <button
                  className="light"
                  type="button"
                  onClick={() => input.current.click()}
                >
                  <Upload />
                  Upload / Paste (keep link)
                </button>
              </div>
            </form>
          ) : (
            settings
          )}
        </div>
      </section>
    </main>
  );
}

function Editor({ doc: d, part, close, update, initial = false }) {
  const info = d.parts[part],
    base = info.box,
    full = part === "full";
  const [box, change] = useState(base),
    [edit, toggle] = useState(!base),
    [clear, set] = useState(initial);
  const drag = useRef(null),
    [error, fail] = useState(""),
    [busy, wait] = useState(false);
  function point(e) {
    const r = e.currentTarget.getBoundingClientRect();
    return [
      Math.round(
        Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)) * d.width,
      ),
      Math.round(
        Math.max(0, Math.min(1, (e.clientY - r.top) / r.height)) * d.height,
      ),
    ];
  }
  function down(e) {
    if (!edit) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    const [x, y] = point(e);
    drag.current = { x, y, box, mode: e.target.dataset.mode || "draw" };
  }
  function move(e) {
    if (!drag.current || !edit) return;
    let { x, y, box: b, mode } = drag.current;
    let [a, c] = point(e);
    if (mode === "move") {
      change([
        Math.max(0, Math.min(d.width - b[2], b[0] + a - x)),
        Math.max(0, Math.min(d.height - b[3], b[1] + c - y)),
        b[2],
        b[3],
      ]);
      return;
    }
    if (mode === "resize") {
      x = b[0];
      y = b[1];
    }
    change([Math.min(x, a), Math.min(y, c), Math.abs(a - x), Math.abs(c - y)]);
  }
  async function save(b) {
    wait(true);
    try {
      const next = await api(
        path(d) + "/regions/" + part,
        post({ box: b, revision: d.revision }, "PUT"),
      );
      update(next);
      close();
    } catch (e) {
      fail(e.message);
    } finally {
      wait(false);
    }
  }
  return (
    <Modal close={close}>
      <div className="pair">
        <div>
          <small className="kicker">
            {edit ? "Adjust crop" : states[info.state]}
          </small>
          <h2>{info.label}</h2>
        </div>
        <button aria-label="Close" className="mini" onClick={close}>
          <X />
        </button>
      </div>
      <div className="bigphoto">
        {edit ? (
          <div
            className="drawing"
            onPointerDown={down}
            onPointerMove={move}
            onPointerUp={() => (drag.current = null)}
            onPointerCancel={() => (drag.current = null)}
          >
            <img
              draggable="false"
              src={src(d, "preview")}
              alt="Original with selection"
            />
            {box && (
              <div data-mode="move" className="rect" style={CSSBox(box, d)}>
                <span data-mode="resize" />
              </div>
            )}
          </div>
        ) : (
          <img src={src(d, part, clear)} alt={info.label} />
        )}
      </div>
      <p className="tip">
        {edit
          ? "Drag across the photo to select an area. Move the box or resize from its lower right corner."
          : info.tip}{" "}
        {box && (
          <b>
            {box[2]} × {box[3]} px
          </b>
        )}
      </p>
      {edit && box && (
        <div className="coords">
          {["Left", "Top", "Width", "Height"].map((s, i) => (
            <label key={s}>
              {s}
              <input
                type="number"
                value={box[i]}
                min={0}
                max={i % 2 ? d.height : d.width}
                onChange={(e) =>
                  change(
                    box.map((v, j) =>
                      i === j ? Math.round(Number(e.target.value)) : v,
                    ),
                  )
                }
              />
            </label>
          ))}
        </div>
      )}
      {error && <p role="alert">{error}</p>}
      <footer className="buttons">
        {!full && (
          <button className="quiet" disabled={busy} onClick={() => save(null)}>
            <EyeOff />
            Not visible
          </button>
        )}
        {!full && !edit && (
          <>
            <button className="light" onClick={() => toggle(true)}>
              <Scissors />
              Adjust
            </button>
            <button
              aria-pressed={clear}
              className="light"
              onClick={() => set(!clear)}
            >
              <Sparkles />
              {clear ? "Show original" : "Clarity"}
            </button>
          </>
        )}
        {edit ? (
          <button
            className="primary"
            onClick={() => save(box)}
            disabled={!box || busy}
          >
            <Check />
            Save crop
          </button>
        ) : (
          <>
            {!full && info.state !== "confirmed" && (
              <button
                className="light"
                onClick={() => save(box)}
                disabled={busy}
              >
                Confirm area
              </button>
            )}
            <a
              className="primary"
              href={src(d, part, clear) + "&download=true"}
              download
            >
              <Download />
              {clear ? "Sharpened PNG" : "Save PNG"}
            </a>
          </>
        )}
      </footer>
    </Modal>
  );
}

function Details({ doc: d, update, run, view, design, cfg, back }) {
  const [part, choose] = useState("border"),
    [modal, open] = useState(null),
    [question, ask] = useState("");
  const focus = d.parts[part];
  const keys = Object.keys(d.parts);
  function show(k, clarity = false) {
    choose(k);
    open({ part: k, clarity });
  }
  function assistant(e) {
    e.preventDefault();
    run("Running Studio Assistant", async () => {
      const action = await api(
        path(d) + "/assistant",
        post({ text: question, provider: assistantProvider }),
      );
      if (action.action === "stage") view(d, action.drape, action.part);
      else if (action.action === "vton_model") {
        setVtonMode("ai_model");
        setVtonOpen(true);
        report(action.llm_reply || action.message || "Opened Mode C (AI Fashion Model) for this saree.");
      } else if (action.action === "vton_personal") {
        setVtonMode("personal_vton");
        setVtonOpen(true);
        report(action.llm_reply || action.message || "Opened Mode D (Personal Try-On). Upload a full-body photo and confirm consent.");
      } else if (action.action === "compare") {
        await loadCollections(true);
        report(action.llm_reply || action.message || "Opened side-by-side comparison.");
      } else if (action.action === "library") {
        setLibraryData(action.library);
        setLibraryOpen(true);
        report(action.llm_reply || "Opened Saree Knowledge Library.");
      } else if (action.action === "restore_original") {
        report(action.llm_reply || action.message || "Restored original design.");
      } else if (action.action === "recolour") {
        report(
          `Recolour plan: change ${action.part} to ${action.target_color} (${action.hex}), preserving ${(action.preserve || []).join(", ")}. Opening AI Design Studio.`,
        );
        design(d);
      } else if (action.action === "chat") {
        report(action.llm_reply || "Assistant responded.");
      } else show(action.part, action.clarity);
    });
  }
  function backup() {
    if (
      confirm(
        "Copy this original photo, any embedded metadata, product details, link and visible crops to your configured Firebase project?",
      )
    )
      run("Saving a private backup", async () => {
        const r = await api(path(d) + "/firebase", { method: "POST" });
        alert(
          "Saved " +
            r.uploaded +
            " files to the configured bucket and the record to Firestore.",
        );
      });
  }

  const [accuracy, setAccuracy] = useState(null);
  const [vtonOpen, setVtonOpen] = useState(false);
  const [vtonMode, setVtonMode] = useState("personal_vton");
  const [vtonQuality, setVtonQuality] = useState("standard");
  const [vtonConsent, setVtonConsent] = useState(false);
  const [vtonFile, setVtonFile] = useState(null);
  const [vtonResult, setVtonResult] = useState(null);
  const [modelsData, setModelsData] = useState(null);
  const [selectedModelId, setSelectedModelId] = useState("neutral_synthetic");
  const [selectedPose, setSelectedPose] = useState("front");
  const [vtonJobs, setVtonJobs] = useState([]);
  const [libraryOpen, setLibraryOpen] = useState(false);
  const [libraryQuery, setLibraryQuery] = useState("");
  const [libraryData, setLibraryData] = useState(null);
  const [collectionsOpen, setCollectionsOpen] = useState(false);
  const [collectionsData, setCollectionsData] = useState(null);
  const [compareData, setCompareData] = useState(null);
  const [compareZoom, setCompareZoom] = useState(1);
  const [assistantProvider, setAssistantProvider] = useState("offline");
  const [classifyInfo, setClassifyInfo] = useState(null);
  const [seoInfo, setSeoInfo] = useState(null);
  const [managerOpen, setManagerOpen] = useState(false);
  const [managerData, setManagerData] = useState(null);
  const [reconOpen, setReconOpen] = useState(false);
  const [reconStatus, setReconStatus] = useState(null);
  const [reconMeta, setReconMeta] = useState(null);
  const [reconMsg, setReconMsg] = useState("");
  const [reconModel, setReconModel] = useState("tripo_h3_1");
  const [reconTex, setReconTex] = useState("standard");
  const [reconConsent, setReconConsent] = useState(false);

  async function loadRecon() {
    setReconMsg("");
    try {
      const st = await api("/api/3d/pipeline");
      setReconStatus(st);
    } catch (e) {
      setReconMsg(e.message || "Could not check 3D pipeline status.");
    }
    try {
      const m = await api(path(d) + "/model/custom/meta");
      setReconMeta(m);
    } catch {
      setReconMeta(null);
    }
  }

  function runFalRecon() {
    run("Generating photorealistic 3D via fal.ai", async () => {
      const m = await api(
        path(d) + "/reconstruct3d",
        post({
          consent: reconConsent,
          provider: "fal",
          mesh_model: reconModel,
          texture_quality: reconTex,
          garment_photo_type: d.layout === "flat" ? "flat-lay" : d.layout === "worn" ? "on-model" : "auto",
          store_io: false,
        }),
      );
      setReconMeta(m);
      setReconMsg(`Generated ${m.filename} (${m.mesh_count} meshes, ${m.vertex_count.toLocaleString()} verts, ~$${m.est_cost_usd}).`);
      report("AI-generated 3D GLB ready.");
    });
  }

  function uploadReconGlb(e) {
    const file = e.target.files?.[0];
    if (!file) return;
    e.target.value = "";
    run("Validating reconstructed 3D GLB", async () => {
      const fd = new FormData();
      fd.append("model_file", file);
      const m = await api(path(d) + "/model/custom", { method: "POST", body: fd });
      setReconMeta(m);
      setReconMsg(`Loaded ${m.filename} (${m.mesh_count} meshes, ${m.vertex_count.toLocaleString()} vertices).`);
      report("Custom reconstructed 3D GLB ready.");
    });
  }

  function removeReconGlb() {
    run("Removing custom 3D GLB", async () => {
      await api(path(d) + "/model/custom", { method: "DELETE" });
      setReconMeta(null);
      setReconMsg("Removed custom GLB.");
    });
  }

  async function loadManager() {
    const r = await api("/api/models/manager");
    setManagerData(r);
  }

  function switchModel(capability, modelId) {
    run("Switching active AI model", async () => {
      await api("/api/models/manager/active", post({ capability, model_id: modelId }));
      await loadManager();
      report(`Switched ${capability} model to ${modelId}.`);
    });
  }

  async function loadVtonMeta() {
    try {
      const [m, j, c, s] = await Promise.all([
        api("/api/models"),
        api("/api/vton/jobs?uid=" + encodeURIComponent(d.id)),
        api(path(d) + "/classify"),
        api(path(d) + "/seo"),
      ]);
      setModelsData(m);
      setVtonJobs(j.jobs || []);
      setClassifyInfo(c);
      setSeoInfo(s);
    } catch {}
  }

  async function loadLibrary(q = libraryQuery) {
    const r = await api("/api/sarees/library?q=" + encodeURIComponent(q || ""));
    setLibraryData(r);
  }

  async function loadCollections(autoCompare = false) {
    const col = await api("/api/collections");
    setCollectionsData(col);
    setCollectionsOpen(true);
    const uids = Array.from(new Set([d.id, ...(col.favourites || []), ...(col.recent || []).map((x) => x.uid)])).slice(0, 4);
    if (autoCompare && uids.length >= 1) {
      const cmp = await api("/api/collections/compare", post({ uids }));
      setCompareData(cmp);
    }
  }

  function toggleFavourite() {
    run("Updating favourites", async () => {
      const col = await api("/api/collections/favourite/" + encodeURIComponent(d.id), { method: "POST" });
      setCollectionsData(col);
      report((col.favourites || []).includes(d.id) ? "Added to favourites." : "Removed from favourites.");
    });
  }

  function queueJob() {
    run("Queuing VTON job", async () => {
      await api("/api/vton/jobs", post({ uid: d.id, mode: vtonMode, quality: vtonQuality }));
      const j = await api("/api/vton/jobs?uid=" + encodeURIComponent(d.id));
      setVtonJobs(j.jobs || []);
    });
  }

  function cancelVtonJob(jobId) {
    run("Cancelling VTON job", async () => {
      await api("/api/vton/jobs/" + encodeURIComponent(jobId) + "/cancel", { method: "POST" });
      const j = await api("/api/vton/jobs?uid=" + encodeURIComponent(d.id));
      setVtonJobs(j.jobs || []);
    });
  }

  function retryVtonJob(jobId) {
    run("Retrying VTON job", async () => {
      await api("/api/vton/jobs/" + encodeURIComponent(jobId) + "/retry", { method: "POST" });
      const j = await api("/api/vton/jobs?uid=" + encodeURIComponent(d.id));
      setVtonJobs(j.jobs || []);
    });
  }

  function checkAccuracy() {
    run("Checking product accuracy", async () => {
      const r = await api(path(d) + "/accuracy-check");
      setAccuracy(r);
    });
  }

  function runVton(e) {
    e.preventDefault();
    run("Generating AI try-on preview (Mode C/D)", async () => {
      let res;
      if (vtonMode === "personal_vton") {
        const form = new FormData();
        form.append("mode", "personal_vton");
        form.append("consent", String(vtonConsent));
        form.append("provider", "fashn_vton_1_5");
        form.append("quality", vtonQuality);
        form.append("pose", selectedPose);
        if (vtonFile) form.append("person_photo", vtonFile);
        res = await api(path(d) + "/vton", { method: "POST", body: form });
      } else {
        res = await api(
          path(d) + "/vton",
          post({
            mode: "ai_model",
            consent: vtonConsent,
            provider: "fashn_vton_1_5",
            quality: vtonQuality,
            pose: selectedPose,
            model_id: selectedModelId,
          }),
        );
      }
      setVtonResult(res);
    });
  }

  function redetect() {
    run("Re-detecting areas", async () => {
      const r = await api(path(d) + "/detect", post({ revision: d.revision }));
      select(r);
      report("Re-detected unconfirmed areas. Confirmed crops were kept.");
    });
  }

  return (
    <main className="content">
      <div className="pagehead">
        <div>
          <button className="back" onClick={back}>
            <ArrowLeft />
            New photo
          </button>
          <h2>{clean(d.name)}</h2>
        </div>
        <div className="buttons">
          {cfg.firebase && (
            <button className="light" onClick={backup}>
              <CloudUpload />
              Back up
            </button>
          )}
          <button className="light" onClick={checkAccuracy}>
            Check Product Accuracy
          </button>
          <button
            className="light"
            onClick={() => {
              const next = !vtonOpen;
              setVtonOpen(next);
              if (next) loadVtonMeta();
            }}
          >
            AI Try-On (C/D)
          </button>
          <button
            className="light"
            onClick={() => {
              const next = !libraryOpen;
              setLibraryOpen(next);
              if (next && !libraryData) loadLibrary("");
            }}
          >
            Saree Library
          </button>
          <button className="light" onClick={toggleFavourite}>
            Favourite
          </button>
          <button className="light" onClick={() => loadCollections(true)}>
            Compare
          </button>
          <button
            className="light"
            onClick={() => {
              const next = !managerOpen;
              setManagerOpen(next);
              if (next) loadManager();
            }}
          >
            AI Model Manager
          </button>
          <button className="light" onClick={redetect}>
            Re-detect
          </button>
          <button className="light" onClick={() => design(d)}>
            <Sparkles />
            AI Design Studio
          </button>
          <a className="light" download href={"/api/" + path(d) + "/bundle"}>
            <Archive />
            Download ZIP
          </a>
          <button
            className="light"
            onClick={() => {
              const next = !reconOpen;
              setReconOpen(next);
              if (next) loadRecon();
            }}
          >
            360° 3D GLB
          </button>
          <button
            className="primary"
            disabled={!d.parts.body.box}
            onClick={() => view(d)}
          >
            <Box />
            Try on in 3D
          </button>
        </div>
      </div>
      {reconOpen && (
        <div className="banner" role="region" aria-label="Photorealistic 360 degree 3D GLB pipeline">
          <div style={{ display: "grid", gap: "8px", width: "100%" }}>
            <strong>Photorealistic 360° 3D Pipeline &amp; Custom GLB</strong>
            <p className="note">
              {reconStatus?.honest_note ||
                "Checking GPU, disk space, and multi-view 3D reconstruction prerequisites…"}
            </p>
            {reconStatus && (
              <div style={{ display: "grid", gap: "4px", fontSize: "0.88rem" }}>
                <div>
                  GPU:{" "}
                  <strong>
                    {reconStatus.gpu_name
                      ? `${reconStatus.gpu_name} (${reconStatus.gpu_vram_gb} GB VRAM)`
                      : "Not detected"}
                  </strong>{" "}
                  · Recommended cache drive:{" "}
                  <strong>{reconStatus.recommended_cache_drive || "N/A"}</strong> · Paid cloud API:{" "}
                  <strong>{reconStatus.paid_api_enabled ? "Opt-in enabled" : "Disabled (opt-in)"}</strong>
                </div>
                {(reconStatus.local_stages || []).map((s) => (
                  <div key={s.stage} className="note">
                    {s.installed ? "✓" : "○"} <strong>{s.label}</strong> — min {s.min_vram_gb} GB VRAM, ~{s.est_disk_gb} GB disk
                  </div>
                ))}
              </div>
            )}
            <div style={{ display: "flex", gap: "10px", flexWrap: "wrap", alignItems: "center" }}>
              <label>
                3D model:{" "}
                <select value={reconModel} onChange={(e) => setReconModel(e.target.value)}>
                  <option value="tripo_h3_1">Tripo H3.1 Image-to-3D ($0.30–$0.40)</option>
                  <option value="hunyuan_v3_1_pro">Hunyuan 3D v3.1 Pro PBR (~$0.70)</option>
                </select>
              </label>
              <label>
                Texture:{" "}
                <select value={reconTex} onChange={(e) => setReconTex(e.target.value)}>
                  <option value="standard">Standard</option>
                  <option value="hd">HD</option>
                </select>
              </label>
              <label>
                <input
                  type="checkbox"
                  checked={reconConsent}
                  onChange={(e) => setReconConsent(e.target.checked)}
                />{" "}
                Consent to send image to fal.ai (X-Fal-Store-IO: 0; FASHN v1.6 $0.075 + 3D GLB)
              </label>
            </div>
            <div style={{ display: "flex", gap: "10px", flexWrap: "wrap", alignItems: "center" }}>
              <button
                className="primary"
                type="button"
                disabled={!reconConsent || !reconStatus?.paid_api_enabled || !reconStatus?.cloud_ready}
                title={reconStatus?.paid_api_enabled ? "Run paid fal.ai generation" : "Paid APIs are disabled by default (set DHAAGA_ENABLE_PAID_API=1 in Dhaaga/.env to opt in)"}
                onClick={runFalRecon}
              >
                {reconStatus?.paid_api_enabled ? "Generate 3D GLB (fal.ai)" : "Paid API Disabled (opt-in)"}
              </button>
              <label className="light" style={{ display: "inline-flex", alignItems: "center", gap: "6px", padding: "8px 12px", cursor: "pointer" }}>
                Upload reconstructed .glb
                <input type="file" accept=".glb,model/gltf-binary" hidden onChange={uploadReconGlb} />
              </label>
              {reconMeta && (
                <>
                  <button className="primary" type="button" onClick={() => view(d, "nivi", "full", "custom")}>
                    <Box />
                    Open Reconstructed 3D ({reconMeta.vertex_count.toLocaleString()} verts)
                  </button>
                  <button className="quiet" type="button" onClick={removeReconGlb}>
                    Remove GLB
                  </button>
                </>
              )}
              <button className="quiet" type="button" onClick={() => setReconOpen(false)}>
                Close
              </button>
            </div>
            {reconMeta?.tryon_url && (
              <div style={{ marginTop: "6px" }}>
                <div className="note" style={{ marginBottom: "4px" }}>Stage 1 · FASHN v1.6 Try-On preview:</div>
                <img
                  src={reconMeta.tryon_url}
                  alt="AI virtual try-on preview"
                  style={{ maxHeight: "220px", borderRadius: "8px", border: "1px solid var(--edge)" }}
                />
              </div>
            )}
            {reconMsg && <p className="note">{reconMsg}</p>}
          </div>
        </div>
      )}
      {d.product && <ProductCard product={d.product} />}
      {vtonOpen && (
        <form className="banner" onSubmit={runVton} role="region" aria-label="AI Virtual Try-On Modes C and D">
          <div style={{ display: "grid", gap: "8px", width: "100%" }}>
            <strong>AI Virtual Try-On (Local Research Only)</strong>
            {classifyInfo && (
              <p className="note">
                Detected input: <strong>{classifyInfo.input_type}</strong> · Pipeline: {classifyInfo.recommended_pipeline}
              </p>
            )}
            <div style={{ display: "flex", gap: "12px", flexWrap: "wrap", alignItems: "center" }}>
              <label>
                <input
                  type="radio"
                  name="vtonMode"
                  checked={vtonMode === "personal_vton"}
                  onChange={() => setVtonMode("personal_vton")}
                />{" "}
                Mode D — Personal Photograph
              </label>
              <label>
                <input
                  type="radio"
                  name="vtonMode"
                  checked={vtonMode === "ai_model"}
                  onChange={() => setVtonMode("ai_model")}
                />{" "}
                Mode C — Fashion Model
              </label>
              <label>
                Quality:{" "}
                <select value={vtonQuality} onChange={(e) => setVtonQuality(e.target.value)}>
                  <option value="standard">Standard (576×768)</option>
                  <option value="high">High (768×1024)</option>
                  <option value="hd">HD (1080×1440)</option>
                </select>
              </label>
              {modelsData && (
                <>
                  <label>
                    Model:{" "}
                    <select value={selectedModelId} onChange={(e) => setSelectedModelId(e.target.value)}>
                      {(modelsData.profiles || []).map((m) => (
                        <option key={m.id} value={m.id} disabled={!m.available}>
                          {m.name} {m.available ? "" : "(Unavailable)"}
                        </option>
                      ))}
                      {(modelsData.custom || []).map((m) => (
                        <option key={m.id} value={m.id}>
                          {m.name} (Custom)
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Pose:{" "}
                    <select value={selectedPose} onChange={(e) => setSelectedPose(e.target.value)}>
                      {(modelsData.poses || []).map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.label}
                        </option>
                      ))}
                    </select>
                  </label>
                </>
              )}
              {vtonMode === "personal_vton" && (
                <input
                  type="file"
                  accept="image/jpeg,image/png,image/webp"
                  onChange={(e) => setVtonFile(e.target.files?.[0] || null)}
                />
              )}
            </div>
            <label>
              <input
                type="checkbox"
                checked={vtonConsent}
                onChange={(e) => setVtonConsent(e.target.checked)}
              />{" "}
              I consent to local AI virtual try-on generation (FASHN VTON v1.5; personal photo is deleted after processing).
            </label>
            <div style={{ display: "flex", gap: "10px", flexWrap: "wrap", alignItems: "center" }}>
              <button className="primary" type="submit" disabled={!vtonConsent}>
                Generate AI Preview
              </button>
              <button className="light" type="button" onClick={queueJob}>
                Queue Job
              </button>
              <button className="quiet" type="button" onClick={() => setVtonOpen(false)}>
                Close
              </button>
            </div>
            {vtonJobs.length > 0 && (
              <div style={{ marginTop: "6px" }}>
                <strong>Job Queue ({vtonJobs.length})</strong>
                <div style={{ display: "grid", gap: "4px", marginTop: "4px" }}>
                  {vtonJobs.slice(-4).map((j) => (
                    <div key={j.job_id} style={{ display: "flex", gap: "8px", alignItems: "center", flexWrap: "wrap" }}>
                      <span className="note">
                        {j.job_id} · {j.quality} · <strong>{j.status}</strong> ({j.stage})
                      </span>
                      {j.status === "queued" && (
                        <button className="quiet" type="button" onClick={() => cancelVtonJob(j.job_id)}>
                          Cancel
                        </button>
                      )}
                      {j.status === "cancelled" && (
                        <button className="quiet" type="button" onClick={() => retryVtonJob(j.job_id)}>
                          Retry
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )}
            {vtonResult && (
              <div style={{ marginTop: "8px" }}>
                <p className="note">
                  <strong>AI-Generated Preview:</strong> {vtonResult.label} · {vtonResult.quality || "standard"} · {vtonResult.seconds}s · {vtonResult.peak_vram_mb} MB VRAM
                  {vtonResult.warning ? " · " + vtonResult.warning : ""}
                </p>
                <img
                  src={vtonResult.image_url}
                  alt="AI virtual try-on preview"
                  style={{ maxWidth: "320px", borderRadius: "10px", marginTop: "6px" }}
                />
              </div>
            )}
          </div>
        </form>
      )}
      {libraryOpen && (
        <div className="banner" role="region" aria-label="Indian Saree Knowledge Library">
          <div style={{ display: "grid", gap: "8px", width: "100%" }}>
            <div style={{ display: "flex", gap: "8px", alignItems: "center", flexWrap: "wrap" }}>
              <strong>Saree Knowledge Library ({libraryData?.total || 30} varieties)</strong>
              <input
                type="search"
                placeholder="Search weave, region, pattern..."
                value={libraryQuery}
                onChange={(e) => {
                  setLibraryQuery(e.target.value);
                  loadLibrary(e.target.value);
                }}
              />
              <button className="quiet" type="button" onClick={() => setLibraryOpen(false)}>
                Close
              </button>
            </div>
            <p className="note">{libraryData?.authenticity_note}</p>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: "8px" }}>
              {(libraryData?.items || []).slice(0, 6).map((item) => (
                <div key={item.id} style={{ padding: "8px", border: "1px solid #ddd", borderRadius: "8px" }}>
                  <strong>{item.name}</strong>
                  <div className="note">{item.region}</div>
                  <div className="note">{item.weaving_technique}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
      {collectionsOpen && (
        <div className="banner" role="region" aria-label="Favourites and Comparison">
          <div style={{ display: "grid", gap: "8px", width: "100%" }}>
            <div style={{ display: "flex", gap: "8px", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap" }}>
              <strong>Unified Visual Comparison (Original vs Extracted vs 3D vs AI Try-On)</strong>
              <label className="note">
                Sync Zoom:{" "}
                <input
                  type="range"
                  min="1"
                  max="2.5"
                  step="0.25"
                  value={compareZoom}
                  onChange={(e) => setCompareZoom(Number(e.target.value))}
                />{" "}
                {Math.round(compareZoom * 100)}%
              </label>
              <button
                className="quiet"
                type="button"
                onClick={(e) => e.currentTarget.closest("[role='region']")?.requestFullscreen?.()}
              >
                Fullscreen
              </button>
              <button className="quiet" type="button" onClick={() => setCollectionsOpen(false)}>
                Close
              </button>
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: "8px" }}>
              <div style={{ padding: "8px", border: "1px solid #ddd", borderRadius: "8px" }}>
                <strong>1. Original Product</strong>
                <div style={{ overflow: "hidden", borderRadius: "6px", marginTop: "6px" }}>
                  <img
                    src={"/api/" + path(d) + "/original"}
                    alt="Original saree"
                    style={{ width: "100%", display: "block", transform: `scale(${compareZoom})`, transformOrigin: "center" }}
                  />
                </div>
              </div>
              <div style={{ padding: "8px", border: "1px solid #ddd", borderRadius: "8px" }}>
                <strong>2. Extracted Body</strong>
                <div style={{ overflow: "hidden", borderRadius: "6px", marginTop: "6px" }}>
                  <img
                    src={crop(d, "body", false)}
                    alt="Extracted body"
                    style={{ width: "100%", display: "block", transform: `scale(${compareZoom})`, transformOrigin: "center" }}
                  />
                </div>
              </div>
              <div style={{ padding: "8px", border: "1px solid #ddd", borderRadius: "8px" }}>
                <strong>3. Interactive 3D (Illustrative Fit)</strong>
                <p className="note">Mode B 3D avatar with 15 drapes & 12 fabric presets.</p>
                <button className="light" type="button" onClick={() => view(d)}>
                  Open 3D Stage
                </button>
              </div>
              <div style={{ padding: "8px", border: "1px solid #ddd", borderRadius: "8px" }}>
                <strong>4. AI Try-On (Mode C/D)</strong>
                {vtonResult ? (
                  <div style={{ overflow: "hidden", borderRadius: "6px", marginTop: "6px" }}>
                    <img
                      src={vtonResult.image_url}
                      alt="AI try-on comparison"
                      style={{ width: "100%", display: "block", transform: `scale(${compareZoom})`, transformOrigin: "center" }}
                    />
                  </div>
                ) : (
                  <p className="note">Run AI Try-On (C/D) to compare here.</p>
                )}
              </div>
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: "8px" }}>
              {(compareData?.items || []).map((item) => (
                <div key={item.id} style={{ padding: "8px", border: "1px solid #ddd", borderRadius: "8px" }}>
                  <strong>{clean(item.name || item.id)}</strong>
                  <div className="note">Colour: {item.colour || "—"} · Fabric: {item.fabric || "—"}</div>
                  <div className="note">Parts: {(item.parts || []).join(", ")}</div>
                </div>
              ))}
            </div>
            {seoInfo && (
              <p className="note">
                <strong>SEO Title:</strong> {seoInfo.title}
              </p>
            )}
          </div>
        </div>
      )}
      {managerOpen && managerData && (
        <div className="banner" role="region" aria-label="AI Model Manager">
          <div style={{ display: "grid", gap: "8px", width: "100%" }}>
            <div style={{ display: "flex", gap: "8px", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap" }}>
              <strong>AI Model Manager (Settings)</strong>
              <span className="note">
                GPU: {managerData.hardware.gpu_name || "CPU"} · RAM: {managerData.hardware.ram_used_gb}/{managerData.hardware.ram_total_gb} GB · E: Free: {managerData.hardware.e_drive_free_gb} GB
              </span>
              <button className="quiet" type="button" onClick={() => setManagerOpen(false)}>
                Close
              </button>
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))", gap: "8px" }}>
              {(managerData.models || []).map((m) => {
                const isActive = managerData.active?.[m.capability] === m.id;
                return (
                  <div key={m.id} style={{ padding: "8px", border: "1px solid #ddd", borderRadius: "8px" }}>
                    <strong>{m.name}</strong> {isActive ? "· Active" : ""}
                    <div className="note">{m.purpose}</div>
                    <div className="note">
                      Licence: {m.license} · Commercial: {m.commercial_eligible ? "Yes" : "No"}
                    </div>
                    <div className="note">
                      Health: {m.health} · Storage: {m.storage_mb} MB · Est. VRAM: {m.vram_estimate_mb} MB
                    </div>
                    {!isActive && (
                      <button
                        className="quiet"
                        type="button"
                        disabled={!m.available}
                        onClick={() => switchModel(m.capability, m.id)}
                      >
                        {m.available ? "Set Active" : "Unavailable"}
                      </button>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      )}
      {accuracy && (
        <div className="banner" role="region" aria-label="Product accuracy check">
          <div>
            <strong>Product Accuracy Check</strong>
            {accuracy.colour_check && (
              <span>
                {" "}
                · CIEDE2000 mean ΔE₀₀: {accuracy.colour_check.mean_delta_e_00} (dominant ΔE₀₀:{" "}
                {accuracy.colour_check.dominant_delta_e_00})
              </span>
            )}
            {accuracy.segmentation?.method && (
              <span> · Method: {accuracy.segmentation.method}</span>
            )}
            <p className="note">{accuracy.honest_note}</p>
          </div>
          <button className="quiet" onClick={() => setAccuracy(null)}>
            Dismiss
          </button>
        </div>
      )}
      <section className="sv-results-hero" aria-label="Detection Results Summary">
        <div className="sv-result-photo-card" onClick={() => show(part)}>
          <img src={src(d, "preview")} alt={clean(d.name)} />
          <div className="sv-analyzed-badge">
            <CheckCircle2 /> Analyzed
          </div>
        </div>
        <div className="sv-results-summary">
          <h2>
            <Sparkles size={26} style={{ color: "var(--sv-gold)" }} />
            Detection Results
          </h2>
          <p className="tip" style={{ margin: 0 }}>
            Real local detector output for <strong>{clean(d.name)}</strong> ({d.layout === "worn" ? "Worn" : "Flat lay"} · {d.width}×{d.height} px · {d.engine || "Local vision"}).
          </p>
          <div className="sv-pred-grid">
            <div className="sv-pred-card">
              {d.parts.body?.box ? (
                <img className="sv-pred-thumb" src={src(d, "body")} alt="Detected body pattern" />
              ) : (
                <span className="sv-feat-icon"><Gem size={22} /></span>
              )}
              <div>
                <small>Body / Pattern Area</small>
                <strong>{d.parts.body?.box ? (states[d.parts.body.state] || "Detected") : "Not visible"}</strong>
                <small>
                  {d.parts.body?.box
                    ? `${d.parts.body.box[2]}×${d.parts.body.box[3]} px`
                    : "Select area below"}
                </small>
              </div>
            </div>
            <div className="sv-pred-card">
              {d.parts.border?.box ? (
                <img className="sv-pred-thumb" src={src(d, "border")} alt="Detected border" />
              ) : (
                <span className="sv-feat-icon"><Zap size={22} /></span>
              )}
              <div>
                <small>Border Area</small>
                <strong>{d.parts.border?.box ? (states[d.parts.border.state] || "Detected") : "Not visible"}</strong>
                <small>
                  {d.parts.border?.box
                    ? `${d.parts.border.box[2]}×${d.parts.border.box[3]} px`
                    : "Select area below"}
                </small>
              </div>
            </div>
          </div>
          <div>
            <small style={{ fontWeight: 600, display: "block", marginBottom: "8px" }}>
              Detected Areas
            </small>
            <div
              className="sv-border-strip-wrap"
              onClick={() => show(d.parts.border?.box ? "border" : "body")}
              title="Click to inspect or adjust border area"
            >
              <img
                src={src(d, d.parts.border?.box ? "border" : d.parts.body?.box ? "body" : "preview")}
                alt="Highlighted detected saree border"
              />
              <span className="sv-border-strip-pill">
                {d.parts.border?.box ? "Border" : "Body"}
              </span>
            </div>
          </div>
          <div className="sv-results-cta">
            <a className="sv-btn-primary" download href={"/api/" + path(d) + "/bundle"}>
              <Download size={17} />
              Download Report
            </a>
            <button className="sv-btn-outline" onClick={back}>
              <Rotate3d size={17} />
              Try Another Image
            </button>
          </div>
        </div>
      </section>
      <div className="workspace">
        <section className="source">
          <div className="pair">
            <b>Source photo</b>
            <a href={"/api/" + path(d) + "/original"} download>
              <Download />
              Original
            </a>
            <a href={"/api/" + path(d) + "/mask"} download>
              <Download />
              Cutout
            </a>
          </div>
          <div className="scene">
            <div className="drawing" onClick={() => show(part)}>
              <img src={src(d, "preview")} alt="Source photo" />
              {focus.box && part !== "full" && (
                <div className="rect" style={CSSBox(focus.box, d)} />
              )}
            </div>
          </div>
          <div className="pair">
            <span>
              <span className="dot" style={{ background: d.colour }} />
              {focus.label}
            </span>
            <button className="back" onClick={() => show(part)}>
              <Expand />
              Review
            </button>
          </div>
        </section>
        <section>
          <div className="pair">
            <h3>Fabric details</h3>
            <small>{keys.filter((k) => d.parts[k].box).length} views</small>
          </div>
          <p className="tip">
            These are suggested areas. Open any view to correct it or mark it
            hidden. The ZIP keeps the original pixels.
          </p>
          <div className="tiles">
            {keys.map((k) => {
              let it = d.parts[k];
              return (
                <button
                  key={k}
                  onMouseEnter={() => choose(k)}
                  onFocus={() => choose(k)}
                  onClick={() => show(k)}
                  className={"tile " + (k === part ? "active" : "")}
                >
                  <div>
                    {it.box ? (
                      <img src={src(d, k === "full" ? "preview" : k)} alt="" />
                    ) : (
                      <span>
                        <Plus /> Select area
                      </span>
                    )}
                    <i>
                      <Expand />
                    </i>
                  </div>
                  <b>{it.label}</b>
                  <small
                    className={
                      "status " +
                      (it.state === "source" ? "original" : it.state)
                    }
                  >
                    {states[it.state]}
                  </small>
                </button>
              );
            })}
          </div>
          {!d.parts.body.box && (
            <p className="warn">Select a body area to turn on 3D preview.</p>
          )}
          <form className="assistant" onSubmit={assistant}>
            <label htmlFor="prompt">
              <Sparkles />
              Studio assistant <small>MCP + Qwen 2.5 7B</small>
              <select
                aria-label="Assistant provider"
                value={assistantProvider}
                onChange={(e) => setAssistantProvider(e.target.value)}
                style={{ marginLeft: "auto" }}
              >
                <option value="offline">Offline Parser</option>
                <option value="ollama">Qwen 2.5 7B (Ollama)</option>
              </select>
            </label>
            <div>
              <input
                id="prompt"
                value={question}
                onChange={(e) => ask(e.target.value)}
                placeholder="Try “Show in 3D” or “Show the border with more clarity”"
                maxLength="250"
                required
              />
              <button className="primary" aria-label="Run command">
                <ArrowRight />
              </button>
            </div>
            <small>
              Ask to show in 3D, request a detail, sharpen a view, or try Nivi, Gujarati, Bengali or Maharashtrian drape.
            </small>
          </form>
        </section>
      </div>
      {modal && (
        <Editor
          doc={d}
          part={modal.part}
          initial={modal.clarity}
          close={() => open(null)}
          update={update}
        />
      )}
    </main>
  );
}

function AuthGate({ children }) {
  const [auth, setAuth] = useState(null);
  const [mode, setMode] = useState("login");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    fetch("/api/auth/me")
      .then((r) => r.json())
      .then(setAuth)
      .catch(() => setAuth({ auth_required: false }));
  }, []);
  if (!auth) return null;
  if (!auth.auth_required || auth.user) return children;
  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const r = await fetch("/api/auth/" + mode, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, password }),
      });
      const data = await r.json().catch(() => ({}));
      if (!r.ok)
        throw new Error(
          typeof data.detail === "string" ? data.detail : "Could not sign in.",
        );
      window.location.reload();
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }
  return (
    <div
      style={{
        minHeight: "100vh",
        display: "grid",
        placeItems: "center",
        background: "#17110f",
        color: "#f5ece2",
        fontFamily: "inherit",
        padding: 24,
      }}
    >
      <form
        onSubmit={submit}
        style={{
          width: "min(380px, 100%)",
          padding: 32,
          borderRadius: 18,
          background: "#251c18",
          border: "1px solid #49372d",
        }}
      >
        <h1 style={{ margin: "0 0 8px", fontSize: 26 }}>Dhaaga</h1>
        <p style={{ margin: "0 0 24px", opacity: 0.75 }}>
          {mode === "login" ? "Sign in to your studio." : "Create a private studio account."}
        </p>
        <label style={{ display: "block", marginBottom: 14 }}>
          <span style={{ display: "block", marginBottom: 6, fontSize: 13 }}>Username</span>
          <input
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            autoComplete="username"
            required
            style={{ width: "100%", padding: 10, borderRadius: 8, border: "1px solid #5c4639", background: "#17110f", color: "inherit" }}
          />
        </label>
        <label style={{ display: "block", marginBottom: 18 }}>
          <span style={{ display: "block", marginBottom: 6, fontSize: 13 }}>Password</span>
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete={mode === "login" ? "current-password" : "new-password"}
            required
            style={{ width: "100%", padding: 10, borderRadius: 8, border: "1px solid #5c4639", background: "#17110f", color: "inherit" }}
          />
        </label>
        {error && <p style={{ color: "#ff9c8a", margin: "0 0 14px", fontSize: 13 }}>{error}</p>}
        <button
          type="submit"
          disabled={busy}
          style={{ width: "100%", padding: 11, borderRadius: 8, border: 0, background: "#c9965b", color: "#17110f", fontWeight: 600, cursor: "pointer" }}
        >
          {busy ? "Working…" : mode === "login" ? "Sign in" : "Create account"}
        </button>
        <button
          type="button"
          onClick={() => { setMode(mode === "login" ? "register" : "login"); setError(""); }}
          style={{ width: "100%", marginTop: 12, padding: 8, border: 0, background: "none", color: "#d9b58a", cursor: "pointer" }}
        >
          {mode === "login" ? "Need an account? Register" : "Already have an account? Sign in"}
        </button>
      </form>
    </div>
  );
}

function FloatingAssistant({ doc, view, design, go, saved }) {
  const [open, setOpen] = useState(false);
  const [provider, setProvider] = useState("offline");
  const [text, setText] = useState("");
  const [reply, setReply] = useState("");
  const [loading, setLoading] = useState(false);

  const quickQuestions = [
    "Show me this saree in 3D.",
    "Show pallu",
    "Sharpen the border",
    "Change the border to dark green.",
    "Compare both designs.",
    "Recommend Kanjivaram saree from the library",
  ];

  async function askText(q) {
    const query = (q ?? text).trim();
    if (!query) return;
    setLoading(true);
    setReply("");
    try {
      const endpoint = doc ? path(doc) + "/assistant" : "assistant/ask";
      const res = await api(endpoint, post({ text: query, provider }));
      if (res.action === "stage" && doc) {
        view(doc, res.drape || "nivi", res.part || "full");
        setReply(res.llm_reply || `Opened 3D view (${res.drape || "nivi"}).`);
      } else if (res.action === "detail" && doc) {
        go("detail");
        setReply(res.llm_reply || `Opened ${res.part || "full"} detail in Photo Studio.`);
      } else if (res.action === "recolour" && doc) {
        design(doc);
        setReply(`Recolour plan: ${res.part} → ${res.target_color} (${res.hex}).`);
      } else if (res.action === "compare") {
        if (doc) go("detail");
        else saved();
        setReply(res.llm_reply || res.message || "Opened comparison.");
      } else if (res.action === "vton_model" || res.action === "vton_personal") {
        if (doc) go("detail");
        setReply(res.llm_reply || res.message || "Open AI Try-On (C/D) in Photo Studio.");
      } else if (res.action === "library") {
        const names = (res.library?.items || []).slice(0, 4).map((x) => x.name).join(", ");
        setReply(res.llm_reply || `Found ${res.library?.count || 0} varieties${names ? ": " + names : ""}.`);
      } else {
        setReply(res.llm_reply || res.message || `Action: ${res.action || "done"}`);
      }
      setText("");
    } catch (e) {
      setReply(e.message || "Could not process question.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <>
      {open && (
        <div className="fab-drawer" role="dialog" aria-label="Quick Studio Assistant">
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "8px" }}>
            <strong style={{ display: "flex", alignItems: "center", gap: "6px" }}>
              <Sparkles size={16} /> Studio Assistant
            </strong>
            <select
              aria-label="Floating assistant provider"
              value={provider}
              onChange={(e) => setProvider(e.target.value)}
            >
              <option value="offline">Offline</option>
              <option value="ollama">Qwen 2.5 7B</option>
            </select>
            <button className="quiet" type="button" onClick={() => setOpen(false)} aria-label="Close assistant">
              <X size={16} />
            </button>
          </div>
          <div className="fab-chips">
            {quickQuestions.map((q) => (
              <button key={q} type="button" onClick={() => askText(q)}>
                {q}
              </button>
            ))}
          </div>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              askText();
            }}
            style={{ display: "flex", gap: "6px" }}
          >
            <input
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder="Ask a question or command…"
              maxLength={250}
              style={{ flex: 1 }}
            />
            <button className="primary" type="submit" disabled={loading} aria-label="Send question">
              <ArrowRight size={16} />
            </button>
          </form>
          {loading && <p className="note">Thinking…</p>}
          {reply && <p className="note">{reply}</p>}
        </div>
      )}
      <button
        className="fab-assistant"
        type="button"
        aria-label="Toggle Studio Assistant"
        aria-expanded={open}
        title="Quick Questions & AI Assistant"
        onClick={() => setOpen((v) => !v)}
      >
        {open ? <X size={20} /> : <Sparkles size={20} />}
      </button>
    </>
  );
}

function App() {
  const [cfg, setCfg] = useState({}),
    [busy, setBusy] = useState(""),
    [error, fail] = useState(""),
    [doc, select] = useState(null);
  const [reset, refresh] = useState(0);
  const [page, change] = useState("home"),
    [items, list] = useState([]),
    [frame, stage] = useState(""),
    [histPage, setHistPage] = useState(1),
    [profileOpen, setProfileOpen] = useState(false),
    [theme, setTheme] = useState(() => {
      try { return localStorage.getItem("sv-theme") || "light"; } catch { return "light"; }
    });
  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    try { localStorage.setItem("sv-theme", theme); } catch {}
  }, [theme]);
  useEffect(() => {
    api("status")
      .then(setCfg)
      .catch(() => fail("Start the Python server to use the studio."));
  }, []);
  function go(p) {
    fail("");
    change(p);
    window.scrollTo(0, 0);
  }
  function start(d, autoStage = false) {
    select(d);
    if (autoStage && d?.parts?.body?.box) view(d);
    else go("detail");
  }
  async function run(message, f) {
    setBusy(message);
    fail("");
    try {
      await f();
    } catch (e) {
      fail(e.message);
    } finally {
      setBusy("");
    }
  }
  function saved() {
    run("Opening this device’s photos", async () => {
      const rows = await api("photos");
      list(rows);
      setHistPage(1);
      go("saved");
    });
  }
  function clearHistory() {
    if (!items.length) return;
    if (!confirm(`Permanently delete all ${items.length} local saree uploads and history?`)) return;
    run("Clearing detection history", async () => {
      for (const item of items) {
        await api(path(item), { method: "DELETE" });
      }
      list([]);
      select(null);
      setHistPage(1);
    });
  }
  function view(d, style = "nivi", part = "full", source = "") {
    select(d);
    stage(
      "/stage/?id=" +
        (d?.id || "sample") +
        "&style=" +
        style +
        "&part=" +
        part +
        (source ? "&source=" + encodeURIComponent(source) : "") +
        "&v=" +
        (d?.revision || 0) +
        "&_t=" +
        Date.now(),
    );
    go("stage");
  }
  function viewDesign(d) {
    select(d);
    go("design");
  }
  function remove(d) {
    if (
      confirm(
        "Permanently delete this local copy and its details? Backups are separate.",
      )
    )
      run("Removing photo", async () => {
        await api(path(d), { method: "DELETE" });
        list(items.filter((item) => item.id !== d.id));
        if (doc?.id === d.id) select(null);
      });
  }
  const home = () => {
    refresh((n) => n + 1);
    select(null);
    go("home");
  };
  const uploadPage = () => {
    refresh((n) => n + 1);
    select(null);
    go("new");
  };
  const watchDemo = () => {
    run("Loading sample saree demo", async () =>
      start(await api("sample/flat", { method: "POST" }), false),
    );
  };
  const PAGE_SIZE = 6;
  const totalPages = Math.max(1, Math.ceil(items.length / PAGE_SIZE));
  const safeHistPage = Math.min(histPage, totalPages);
  const pageItems = items.slice((safeHistPage - 1) * PAGE_SIZE, safeHistPage * PAGE_SIZE);
  return (
    <div className="sv-shell">
      {page !== "stage" && <FloralDecor />}
      <header className="sv-header">
        <button className="sv-logo" onClick={home}>
          <LotusLogo />
          SareeVision
        </button>
        <nav className="sv-nav" aria-label="Main navigation">
          <button aria-pressed={page === "home"} onClick={home}>
            Home
          </button>
          <button
            aria-pressed={page === "new" || page === "detail" || page === "stage" || page === "design"}
            onClick={() => (doc ? go("detail") : uploadPage())}
          >
            Detect
          </button>
          <button aria-pressed={page === "saved"} onClick={saved}>
            History
          </button>
          <button aria-pressed={page === "about"} onClick={() => go("about")}>
            About
          </button>
        </nav>
        <div className="sv-header-actions">
          <button
            className="sv-theme-toggle"
            type="button"
            aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
            title={theme === "dark" ? "Light mode" : "Dark mode"}
            onClick={() => setTheme((t) => (t === "dark" ? "light" : "dark"))}
          >
            <Sun size={16} className="sv-sun" />
            <Moon size={16} className="sv-moon" />
          </button>
          <button
            className="sv-profile-btn"
            type="button"
            aria-label="Workspace profile"
            aria-expanded={profileOpen}
            onClick={() => setProfileOpen((v) => !v)}
          >
            <User size={18} />
          </button>
          {profileOpen && (
            <div className="sv-profile-pop" role="region" aria-label="Workspace summary">
              <strong>Local Studio Profile</strong>
              <small>Single-user private workspace · data stored locally on this device.</small>
              <button className="sv-btn-outline" style={{ padding: "8px 12px" }} onClick={() => { setProfileOpen(false); view(doc); }}>
                <Box size={15} /> Open 3D Viewer
              </button>
              <button className="sv-btn-rose" style={{ padding: "8px 12px" }} onClick={() => { setProfileOpen(false); go("design"); }}>
                <Sparkles size={15} /> AI Design Studio
              </button>
            </div>
          )}
        </div>
      </header>
      {error && (
        <div className="error" role="alert">
          <Info />
          {error}
          <button onClick={() => fail("")}>
            <X />
          </button>
        </div>
      )}
      {page === "home" && (
        <HomePage onUpload={uploadPage} onDemo={watchDemo} onNavigate={go} />
      )}
      {page === "about" && (
        <AboutPage onUpload={uploadPage} onViewer={() => view(doc)} />
      )}
      {page === "new" && (
        <NewPhoto
          key={reset}
          start={(d) => start(d, false)}
          run={run}
          cfg={cfg}
          viewer={() => view(null)}
        />
      )}
      {page === "detail" && doc && (
        <Details
          doc={doc}
          update={select}
          run={run}
          view={view}
          design={viewDesign}
          cfg={cfg}
          back={uploadPage}
        />
      )}
      {page === "stage" && (
        <iframe key={frame} src={frame} title="3D saree viewer" allowFullScreen />
      )}
      {page === "design" && (
        <Design doc={doc} run={run} back={() => (doc ? go("detail") : home())} status={cfg.design} />
      )}
      {page === "saved" && (
        <main className="content" style={{ position: "relative", zIndex: 1 }}>
          <div className="sv-history-head">
            <div className="sv-history-title">
              <div className="sv-history-icon"><History /></div>
              <div>
                <h2 style={{ color: "var(--sv-primary)", margin: 0 }}>Your Detection History</h2>
                <p className="tip" style={{ margin: "4px 0 0" }}>
                  View and manage your past uploads stored locally on this device.
                </p>
              </div>
            </div>
            {items.length > 0 && (
              <button className="sv-btn-outline" onClick={clearHistory}>
                <Trash2 size={16} />
                Clear History
              </button>
            )}
          </div>
          {!items.length ? (
            <button className="sv-drop-card" onClick={uploadPage} style={{ maxWidth: "560px", margin: "24px auto" }}>
              <FolderOpen size={36} style={{ color: "var(--sv-primary)" }} />
              <strong>No uploads yet</strong>
              <small>Upload your first saree photo to see detection history here.</small>
              <span className="sv-btn-primary">Upload Saree <ArrowRight size={16} /></span>
            </button>
          ) : (
            <>
              <div className="sv-history-grid">
                {pageItems.map((d) => (
                  <article key={d.id} className="sv-hist-card">
                    <button
                      type="button"
                      onClick={() => remove(d)}
                      aria-label={"Delete " + d.name}
                      title="Delete upload"
                      style={{
                        position: "absolute",
                        top: "22px",
                        right: "22px",
                        width: "32px",
                        height: "32px",
                        borderRadius: "50%",
                        background: "rgba(64,32,29,0.72)",
                        color: "#fff",
                      }}
                    >
                      <Trash2 size={15} />
                    </button>
                    <img className="sv-hist-thumb" src={src(d, "preview")} alt={d.name} />
                    <div className="sv-hist-meta">
                      <div className="sv-hist-date">
                        <Calendar size={14} />
                        {new Date(d.created).toLocaleDateString(undefined, {
                          month: "short",
                          day: "numeric",
                          year: "numeric",
                        })}
                      </div>
                      <span className="sv-pill" style={{ padding: "4px 10px", fontSize: "0.78rem" }}>
                        {d.product?.store || (d.layout === "worn" ? "Worn Saree" : "Flat Lay")}
                      </span>
                      <strong style={{ color: "var(--sv-ink)", overflowWrap: "anywhere" }}>
                        {clean(d.name)}
                      </strong>
                    </div>
                    <div className="sv-hist-actions">
                      <button type="button" onClick={() => start(d)}>
                        <Eye size={15} /> View
                      </button>
                      <a download href={"/api/" + path(d) + "/bundle"}>
                        <Download size={15} /> Download
                      </a>
                    </div>
                  </article>
                ))}
              </div>
              {totalPages > 1 && (
                <div className="sv-pagination" role="navigation" aria-label="History pages">
                  <button
                    type="button"
                    disabled={safeHistPage <= 1}
                    aria-label="Previous page"
                    onClick={() => setHistPage((p) => Math.max(1, p - 1))}
                  >
                    <ChevronLeft size={16} />
                  </button>
                  {Array.from({ length: totalPages }, (_, i) => i + 1).map((n) => (
                    <button
                      key={n}
                      type="button"
                      aria-current={n === safeHistPage ? "page" : undefined}
                      onClick={() => setHistPage(n)}
                    >
                      {n}
                    </button>
                  ))}
                  <button
                    type="button"
                    disabled={safeHistPage >= totalPages}
                    aria-label="Next page"
                    onClick={() => setHistPage((p) => Math.min(totalPages, p + 1))}
                  >
                    <ChevronRight size={16} />
                  </button>
                </div>
              )}
            </>
          )}
        </main>
      )}
      {busy && (
        <div className="busy" role="status">
          <div>
            <LoaderCircle />
            {busy}…
          </div>
        </div>
      )}
      <FloatingAssistant doc={doc} view={view} design={viewDesign} go={go} saved={saved} />
    </div>
  );
}
createRoot(document.getElementById("root")).render(
  <AuthGate>
    <App />
  </AuthGate>,
);
