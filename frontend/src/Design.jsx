import React, { useEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  Brush,
  Check,
  Columns2,
  Copy,
  Download,
  Edit3,
  Eraser,
  GitBranch,
  Info,
  Lasso,
  Layers,
  Plus,
  Redo2,
  RotateCcw,
  Save,
  SlidersHorizontal,
  Sparkles,
  Square,
  Star,
  Trash2,
  Undo2,
  Wand2,
} from "lucide-react";
import { api, post } from "./api.js";
import { drawDraft, point, rectangleFrom, tintMask } from "./canvas/selection.js";

const img = (v) => v.image_url + "?v=" + encodeURIComponent(v.image_hash.slice(0, 12));
const stamp = (s) => new Date(s * 1000).toLocaleString();

export function Design({ doc, run, back, status }) {
  const [projects, setProjects] = useState([]);
  const [active, setActive] = useState(null);
  const [selectedId, setSelectedId] = useState("");
  const [baseId, setBaseId] = useState("");
  const [split, setSplit] = useState(50);
  const [side, setSide] = useState(false);
  const [diff, setDiff] = useState(null);
  const [tab, setTab] = useState("compare");
  const [tool, setTool] = useState("rectangle");
  const [component, setComponent] = useState("saree");
  const [radius, setRadius] = useState(16);
  const [feather, setFeather] = useState(0);
  const [operation, setOperation] = useState("recolour");
  const [opParams, setOpParams] = useState({ hue: 25, tint: "#8B1E3F", strength: 0.55, factor: 1.15, radius: 3 });
  const [session, setSession] = useState(null);
  const [overlay, setOverlay] = useState("");
  const [preview, setPreview] = useState(null);
  const [drag, setDrag] = useState(null);
  const [providers, setProviders] = useState(null);
  const [jobs, setJobs] = useState([]);
  const [preset, setPreset] = useState("zari-highlight");
  const [genStrength, setGenStrength] = useState(0.7);
  const [genFeather, setGenFeather] = useState(0);
  const [sourcePart, setSourcePart] = useState("");
  const [genModel, setGenModel] = useState("offline-generative");
  const canvasRef = useRef(null);

  async function reload(pid = active?.project.id) {
    const list = await api("design/projects");
    setProjects(list.projects);
    if (pid) {
      const data = await api("design/projects/" + pid);
      setActive(data);
      setSelectedId((old) =>
        data.versions.some((v) => v.id === old) ? old : data.project.current_version_id
      );
      setBaseId((old) =>
        data.versions.some((v) => v.id === old)
          ? old
          : (data.versions.find((v) => v.depth === 0) || data.versions[0])?.id || ""
      );
    } else {
      setActive(null);
    }
  }

  useEffect(() => {
    run("Opening creative projects", () => reload(null));
  }, []);

  useEffect(() => {
    if (!active || !selectedId || !baseId) return;
    setDiff(null);
    api("design/projects/" + active.project.id + "/compare?left=" + baseId + "&right=" + selectedId)
      .then(setDiff)
      .catch(() => setDiff(null));
  }, [active?.project.id, baseId, selectedId]);

  useEffect(() => {
    setSession(null);
    setOverlay("");
    setPreview(null);
    setDrag(null);
    if (!active || !selectedId) return;
    api("design/projects/" + active.project.id + "/selection?version_id=" + selectedId)
      .then(setSession)
      .catch(() => setSession(null));
  }, [active?.project.id, selectedId]);

  useEffect(() => {
    let cancelled = false;
    if (!session?.mask_base64) {
      setOverlay("");
      return () => { cancelled = true; };
    }
    tintMask(session.mask_base64).then((url) => {
      if (!cancelled) setOverlay(url);
    });
    return () => { cancelled = true; };
  }, [session?.mask_base64]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    drawDraft(canvas.getContext("2d"), tool, drag, radius);
  }, [drag, tool, radius, tab, selectedId]);

  useEffect(() => {
    api("design/providers").then(setProviders).catch(() => setProviders(null));
    api("design/jobs").then((r) => setJobs(r.jobs || [])).catch(() => {});
  }, []);

  useEffect(() => {
    if (!jobs.some((j) => j.status === "queued" || j.status === "running")) return;
    const timer = setInterval(() => {
      api("design/jobs").then((r) => setJobs(r.jobs || [])).catch(() => {});
    }, 2500);
    return () => clearInterval(timer);
  }, [jobs]);

  useEffect(() => {
    const done = jobs.find((j) => j.status === "succeeded" && j.project_id === active?.project.id);
    if (done?.version_id) {
      reload(done.project_id).then(() => setSelectedId(done.version_id));
    }
  }, [jobs.map((j) => j.status + ":" + (j.version_id || "")).join("|")]);

  function select(action, geometry = {}) {
    if (!active || !selected) return;
    run("Updating selection", async () => {
      const r = await api("design/projects/" + active.project.id + "/selection", post({
        version_id: selected.id, tool: action, geometry,
      }));
      setSession(r);
      setPreview(null);
    });
  }

  function startStroke(e) {
    if (!selected || !canvasRef.current) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    const p = point(e, e.currentTarget, selected.width, selected.height);
    setDrag({ tool, points: [p] });
  }

  function moveStroke(e) {
    if (!drag || !canvasRef.current || !selected) return;
    const p = point(e, e.currentTarget, selected.width, selected.height);
    setDrag((old) => ({ ...old, points: [...old.points, p] }));
  }

  function endStroke() {
    if (!drag || !selected) return;
    const pts = drag.points;
    setDrag(null);
    if (tool === "rectangle" && pts.length > 1) {
      select("rectangle", { box: rectangleFrom(pts[0], pts[pts.length - 1]) });
    } else if ((tool === "brush" || tool === "eraser") && pts.length) {
      select(tool, { points: pts, radius });
    } else if (tool === "lasso" && pts.length > 2) {
      select("lasso", { polygon: pts });
    }
  }

  function makePreview() {
    if (!active || !selected) return;
    const params = operation === "recolour"
      ? { hue: Number(opParams.hue), tint: opParams.tint, strength: Number(opParams.strength) }
      : operation === "blur"
        ? { radius: Number(opParams.radius) }
        : { factor: Number(opParams.factor), strength: Number(opParams.strength) };
    run("Rendering offline preview", async () => {
      const r = await api("design/projects/" + active.project.id + "/preview", post({
        version_id: selected.id, operation, params, feather: Number(feather),
      }));
      setPreview(r);
    });
  }

  function savePreview() {
    if (!active || !selected || !preview) return;
    const label = prompt("Name this edited version:", operation + " · " + selected.label);
    if (!label || !label.trim()) return;
    run("Saving edited version", async () => {
      const r = await api("design/projects/" + active.project.id + "/save-preview", post({
        parent_version_id: selected.id,
        label: label.trim(),
        image_base64: preview.image_base64,
        mask_base64: preview.mask_base64,
        editing_params: preview.editing_params,
        selected_region: { edit: preview.selected_region, selection: session?.region },
      }));
      await reload(active.project.id);
      setSelectedId(r.id);
      setPreview(null);
    });
  }

  function generate() {
    if (!active || !selected) return;
    const params = {
      strength: Number(genStrength),
      feather: Number(genFeather),
      seed: 7,
    };
    if (sourcePart) params.source_part = sourcePart;
    run("Queueing offline generation", async () => {
      const job = await api("design/jobs", post({
        project_id: active.project.id,
        parent_version_id: selected.id,
        model_id: genModel,
        preset,
        params,
      }));
      setJobs((old) => [job, ...old.filter((j) => j.id !== job.id)]);
    });
  }

  function cancelJob(jid) {
    run("Cancelling generation job", async () => {
      await api("design/jobs/" + jid + "/cancel", { method: "POST" });
      const r = await api("design/jobs");
      setJobs(r.jobs || []);
    });
  }

  function create() {
    run("Creating creative workspace", async () => {
      const r = await api("design/projects", post({ origin_photo_id: doc.id }));
      await reload(r.project.id);
      setSelectedId(r.version.id);
      setBaseId(r.version.id);
    });
  }

  function versionAction(label, path, method = "POST", body = null) {
    run(label, async () => {
      const r = body ? await api(path, post(body, method)) : await api(path, { method });
      await reload(active.project.id);
      if (path.includes("/versions/") && r?.id) setSelectedId(r.id);
    });
  }

  const versions = active?.versions || [];
  const selected = versions.find((v) => v.id === selectedId) || versions[versions.length - 1];
  const base = versions.find((v) => v.id === baseId) || versions.find((v) => v.depth === 0);

  return (
    <main className="content design-wrap">
      <div className="pagehead">
        <div>
          <button className="back" onClick={back}>
            <ArrowLeft /> Photo studio
          </button>
          <p className="kicker">
            <span /> Mode B · AI Creative Studio
          </p>
          <h2>Design workspace</h2>
          <p className="tip">
            A separate workspace for creative versions. Your original photo,
            colours, patterns and manifests are never overwritten.
          </p>
        </div>
        <div className="buttons">
          {doc && (
            <button className="primary" onClick={create}>
              <Plus /> Start from this photo
            </button>
          )}
        </div>
      </div>

      <div className="design-banner">
        <b>Original product vs creative design</b>
        <small className="tip">
          Every creative project starts with an immutable copy of the original photo.
          Only approved versions can be considered for 3D or marketing later.
        </small>
      </div>

      {!active ? (
        <section className="design-panel">
          <h3>My creative projects</h3>
          {!projects.length ? (
            <p className="tip">
              {doc
                ? "Choose “Start from this photo” above to create V1 — Original saree."
                : "Open a photo in Photo studio first, then start a creative project."}
            </p>
          ) : (
            <div className="design-projects">
              {projects.map((p) => (
                <div className="design-project" key={p.id}>
                  <div>
                    <b>{p.name}</b>
                    <small>
                      {p.version_count} versions · {stamp(p.updated)}
                      {p.favourite ? " · Favourite" : ""}
                    </small>
                  </div>
                  <div className="row">
                    <button className="primary" onClick={() => run("Opening project", () => reload(p.id))}>
                      Open <ArrowRight />
                    </button>
                    <button
                      aria-label={"Delete " + p.name}
                      onClick={() => {
                        if (confirm("Permanently delete this creative project and all its versions? Your original photo stays."))
                          run("Deleting project", async () => {
                            await api("design/projects/" + p.id, post({ confirm: true }, "DELETE"));
                            await reload(null);
                          });
                      }}
                    >
                      <Trash2 />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      ) : (
        <div className="design-grid">
          <section className="design-panel">
            <div className="row">
              <button className="back" onClick={() => run("Opening projects", () => reload(null))}>
                <ArrowLeft /> Projects
              </button>
              <b>{active.project.version_count} versions</b>
            </div>
            <h3>{active.project.name}</h3>
            <div className="row">
              <button
                onClick={() => {
                  const name = prompt("Rename this project:", active.project.name);
                  if (name && name.trim())
                    run("Renaming project", async () => {
                      await api("design/projects/" + active.project.id, post({ name: name.trim() }, "PATCH"));
                      await reload(active.project.id);
                    });
                }}
              >
                <Edit3 /> Rename
              </button>
              <button
                onClick={() =>
                  versionAction("Updating favourite", "design/projects/" + active.project.id, "PATCH", {
                    favourite: !active.project.favourite,
                  })
                }
              >
                <Star fill={active.project.favourite ? "currentColor" : "none"} />
              </button>
              <button
                onClick={() => {
                  if (confirm("Permanently delete this creative project and all its versions? Your original photo stays."))
                    run("Deleting project", async () => {
                      await api("design/projects/" + active.project.id, post({ confirm: true }, "DELETE"));
                      await reload(null);
                    });
                }}
              >
                <Trash2 />
              </button>
            </div>
            <h3>Version history</h3>
            <div className="design-versions">
              {versions.map((v) => (
                <div
                  key={v.id}
                  className={"design-version" + (v.id === selectedId ? " selected" : "")}
                  style={{ marginLeft: Math.min(v.depth, 5) * 8 }}
                  onClick={() => setSelectedId(v.id)}
                >
                  <img src={img(v)} alt="" />
                  <div>
                    <b>{v.label}</b>
                    <small>
                      V{v.depth + 1} · {v.approval_status} · {v.ai_model}
                      {v.favourite ? " · ★" : ""}
                      {v.editing_params?.branched_from ? " · branch" : ""}
                    </small>
                  </div>
                </div>
              ))}
            </div>
          </section>

          <section className="design-panel">
            <div className="row">
              <h3>Workspace</h3>
              <button aria-pressed={tab === "compare"} onClick={() => setTab("compare")}>
                <Columns2 /> Compare
              </button>
              <button aria-pressed={tab === "edit"} onClick={() => setTab("edit")}>
                <SlidersHorizontal /> Select &amp; edit
              </button>
              <button aria-pressed={tab === "generate"} onClick={() => setTab("generate")}>
                <Sparkles /> Generate
              </button>
            </div>
            {tab === "compare" ? (
              <>
                <div className="row">
                  <label className="tip">
                    Before{" "}
                    <select value={base?.id || ""} onChange={(e) => setBaseId(e.target.value)}>
                      {versions.map((v) => (
                        <option key={v.id} value={v.id}>{v.label}</option>
                      ))}
                    </select>
                  </label>
                  <button onClick={() => setSide(!side)}>
                    <Columns2 /> {side ? "Slider" : "Side by side"}
                  </button>
                </div>
                {selected && base ? (
                  side ? (
                    <div className="design-side">
                      <figure>
                        <img src={img(base)} alt="Before" />
                        <figcaption>Before · {base.label}</figcaption>
                      </figure>
                      <figure>
                        <img src={img(selected)} alt="After" />
                        <figcaption>After · {selected.label}</figcaption>
                      </figure>
                    </div>
                  ) : (
                    <>
                      <div className="design-compare" style={{ "--split": split + "%" }}>
                        <img src={img(base)} alt="Before" />
                        <div className="after">
                          <img src={img(selected)} alt="After" />
                        </div>
                      </div>
                      <input
                        className="design-slider"
                        type="range"
                        min="0"
                        max="100"
                        value={split}
                        aria-label="Before and after slider"
                        onChange={(e) => setSplit(Number(e.target.value))}
                      />
                      <small className="tip">
                        Before: {base.label} · After: {selected.label}
                      </small>
                    </>
                  )
                ) : (
                  <p className="tip">Select a version to compare.</p>
                )}
              </>
            ) : tab === "generate" ? (
              <div className="design-tools">
                <div className="design-banner">
                  <b>Offline-first generation</b>
                  <small className="tip">
                    Deterministic CPU presets stay inside the selected mask; pixels outside the
                    mask remain bit-identical. Registered local or external models require your
                    own configuration, licence or key.
                  </small>
                </div>
                <div className="row">
                  <label className="tip">
                    Preset{" "}
                    <select value={preset} onChange={(e) => setPreset(e.target.value)}>
                      {(providers?.presets || ["zari-highlight", "pallu-repeat", "motif-scatter", "fabric-reweave", "palette-transfer"]).map((p) => (
                        <option key={p} value={p}>{p}</option>
                      ))}
                    </select>
                  </label>
                  <label className="tip">
                    Model{" "}
                    <select value={genModel} onChange={(e) => setGenModel(e.target.value)}>
                      {(providers?.models || []).filter((m) => m.status === "available").map((m) => (
                        <option key={m.id} value={m.id}>{m.name}</option>
                      ))}
                    </select>
                  </label>
                  <label className="tip">
                    Texture source{" "}
                    <select value={sourcePart} onChange={(e) => setSourcePart(e.target.value)}>
                      <option value="">Auto</option>
                      {["pallu", "border", "body", "texture", "work", "full"].map((p) => (
                        <option key={p} value={p}>{p}</option>
                      ))}
                    </select>
                  </label>
                </div>
                <div className="row">
                  <label className="tip">
                    Strength {Math.round(genStrength * 100)}%{" "}
                    <input type="range" min="0.05" max="1" step="0.05" value={genStrength}
                      onChange={(e) => setGenStrength(Number(e.target.value))} />
                  </label>
                  <label className="tip">
                    Feather {genFeather}px{" "}
                    <input type="range" min="0" max="25" value={genFeather}
                      onChange={(e) => setGenFeather(Number(e.target.value))} />
                  </label>
                  <button className="primary" onClick={generate} disabled={!selected || !session?.stats?.selected_pixels}>
                    <Sparkles /> Generate version
                  </button>
                </div>
                <small className="tip">
                  {session?.stats?.selected_pixels
                    ? `${session.stats.selected_pixels.toLocaleString()} pixels selected on ${selected.label}.`
                    : "Open Select & edit and choose a region before generating."}
                </small>
                <h4>Model registry</h4>
                <div className="design-facts">
                  {(providers?.models || []).map((m) => (
                    <span key={m.id}>
                      {m.name} · {m.status} · {m.offline ? "Offline" : "External"}
                      {m.requires_config ? ` · ${m.requires_config}` : ""}
                    </span>
                  ))}
                </div>
                <h4>Generation queue</h4>
                {jobs.length ? (
                  <div className="design-facts">
                    {jobs.map((j) => (
                      <div key={j.id} className="row">
                        <span>
                          {j.preset} · {j.status} · {Math.round((j.progress || 0) * 100)}%
                          {j.error ? ` · ${j.error}` : ""}
                          {j.version_id ? ` · version ${j.version_id.slice(0, 8)}` : ""}
                        </span>
                        {(j.status === "queued" || j.status === "running") && (
                          <button onClick={() => cancelJob(j.id)}>Cancel</button>
                        )}
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="tip">No generation jobs yet.</p>
                )}
              </div>
            ) : (
              <div className="design-tools">
                <div className="row">
                  {[
                    ["rectangle", "Box", Square],
                    ["brush", "Brush", Brush],
                    ["lasso", "Lasso", Lasso],
                    ["eraser", "Eraser", Eraser],
                  ].map(([id, label, Icon]) => (
                    <button
                      key={id}
                      aria-pressed={tool === id}
                      className={tool === id ? "primary" : ""}
                      onClick={() => setTool(id)}
                    >
                      <Icon /> {label}
                    </button>
                  ))}
                </div>
                <div className="row">
                  <label className="tip">
                    Component{" "}
                    <select value={component} onChange={(e) => setComponent(e.target.value)}>
                      {["saree", "border", "pallu", "body", "embroidery", "zari", "blouse", "background", "full"].map((c) => (
                        <option key={c} value={c}>{c}</option>
                      ))}
                    </select>
                  </label>
                  <button onClick={() => select("component", { component })}>
                    <Layers /> Select component
                  </button>
                  <button onClick={() => select("undo")} disabled={!session?.can_undo}>
                    <Undo2 /> Undo
                  </button>
                  <button onClick={() => select("redo")} disabled={!session?.can_redo}>
                    <Redo2 /> Redo
                  </button>
                  <button onClick={() => select("invert")}>Invert</button>
                  <button onClick={() => select("clear")}>Clear</button>
                </div>
                <div className="row">
                  <label className="tip">
                    Brush {radius}px{" "}
                    <input type="range" min="1" max="200" value={radius} onChange={(e) => setRadius(Number(e.target.value))} />
                  </label>
                  <label className="tip">
                    Feather {feather}px{" "}
                    <input type="range" min="0" max="25" value={feather} onChange={(e) => setFeather(Number(e.target.value))} />
                  </label>
                </div>
                {selected ? (
                  <div className="design-canvas">
                    <img src={img(selected)} alt={selected.label} />
                    {overlay && <img className="design-mask-overlay" src={overlay} alt="" />}
                    <canvas
                      ref={canvasRef}
                      width={selected.width}
                      height={selected.height}
                      className="design-draw"
                      onPointerDown={startStroke}
                      onPointerMove={moveStroke}
                      onPointerUp={endStroke}
                      onPointerCancel={() => setDrag(null)}
                    />
                  </div>
                ) : (
                  <p className="tip">Select a version to edit.</p>
                )}
                <small className="tip">
                  {session?.stats
                    ? `${session.stats.selected_pixels.toLocaleString()} pixels (${(session.stats.fraction * 100).toFixed(1)}%) selected · ${session.history_depth} history steps`
                    : "Draw a rectangle, brush stroke or lasso to begin."}
                  {session?.hint ? ` · ${session.hint}` : ""}
                </small>
                <div className="design-offline">
                  <div className="row">
                    <h4>Offline edits · CPU only</h4>
                    <select value={operation} onChange={(e) => setOperation(e.target.value)}>
                      {["recolour", "brightness", "contrast", "saturate", "sharpen", "blur"].map((op) => (
                        <option key={op} value={op}>{op}</option>
                      ))}
                    </select>
                    {operation === "recolour" && (
                      <>
                        <label className="tip">Hue {opParams.hue}°{" "}
                          <input type="range" min="-180" max="180" value={opParams.hue}
                            onChange={(e) => setOpParams((o) => ({ ...o, hue: Number(e.target.value) }))} />
                        </label>
                        <label className="tip">Tint{" "}
                          <input type="color" value={opParams.tint}
                            onChange={(e) => setOpParams((o) => ({ ...o, tint: e.target.value }))} />
                        </label>
                        <label className="tip">Strength {Math.round(opParams.strength * 100)}%{" "}
                          <input type="range" min="0" max="1" step="0.05" value={opParams.strength}
                            onChange={(e) => setOpParams((o) => ({ ...o, strength: Number(e.target.value) }))} />
                        </label>
                      </>
                    )}
                    {["brightness", "contrast", "saturate"].includes(operation) && (
                      <label className="tip">Factor {opParams.factor}×{" "}
                        <input type="range" min="0.4" max="1.8" step="0.05" value={opParams.factor}
                          onChange={(e) => setOpParams((o) => ({ ...o, factor: Number(e.target.value) }))} />
                      </label>
                    )}
                    {operation === "sharpen" && (
                      <label className="tip">Strength {opParams.strength}×{" "}
                        <input type="range" min="0" max="2" step="0.1" value={opParams.strength}
                          onChange={(e) => setOpParams((o) => ({ ...o, strength: Number(e.target.value) }))} />
                      </label>
                    )}
                    {operation === "blur" && (
                      <label className="tip">Radius {opParams.radius}px{" "}
                        <input type="range" min="1" max="25" value={opParams.radius}
                          onChange={(e) => setOpParams((o) => ({ ...o, radius: Number(e.target.value) }))} />
                      </label>
                    )}
                    <button className="primary" onClick={makePreview}>
                      <Wand2 /> Preview
                    </button>
                  </div>
                  {preview && (
                    <div className="design-preview">
                      <img src={"data:image/png;base64," + preview.image_base64} alt="Offline edit preview" />
                      <div className="row">
                        <button className="primary" onClick={savePreview}><Save /> Save as version</button>
                        <button onClick={() => setPreview(null)}>Discard</button>
                      </div>
                      <small className="tip">
                        {preview.stats.changed_pixels.toLocaleString()} pixels changed inside the selection;
                        pixels outside the mask are bit-identical.
                      </small>
                    </div>
                  )}
                </div>
              </div>
            )}
          </section>

          <section className="design-panel">
            <h3>{selected?.label || "Version"}</h3>
            {selected && (
              <>
                <div className="design-facts">
                  <span>Parent: {selected.parent_version_id ? selected.parent_version_id.slice(0, 8) : "None (V1 original)"}</span>
                  <span>Branch: {selected.branch_id.slice(0, 8)} · Depth {selected.depth}</span>
                  <span>Model: {selected.ai_model} · Status: {selected.approval_status}</span>
                  <span>Created: {stamp(selected.created)}</span>
                  <span>Pixels: {selected.width} × {selected.height} · {selected.bytes} bytes</span>
                  {selected.user_prompt && <span>Prompt: {selected.user_prompt}</span>}
                </div>
                <div className="row">
                  <button className="primary" onClick={() => versionAction("Restoring version", "design/versions/" + selected.id + "/restore")}>
                    <RotateCcw /> Restore
                  </button>
                  <button onClick={() => versionAction("Duplicating version", "design/versions/" + selected.id + "/duplicate")}>
                    <Copy /> Duplicate
                  </button>
                  <button onClick={() => versionAction("Creating branch", "design/versions/" + selected.id + "/branch")}>
                    <GitBranch /> Branch
                  </button>
                </div>
                <div className="row">
                  <button
                    onClick={() => {
                      const label = prompt("Rename this version:", selected.label);
                      if (label && label.trim())
                        versionAction("Renaming version", "design/versions/" + selected.id, "PATCH", { label: label.trim() });
                    }}
                  >
                    <Edit3 /> Rename
                  </button>
                  <button
                    onClick={() =>
                      versionAction("Updating favourite", "design/versions/" + selected.id, "PATCH", {
                        favourite: !selected.favourite,
                      })
                    }
                  >
                    <Star fill={selected.favourite ? "currentColor" : "none"} /> Favourite
                  </button>
                  <button
                    onClick={() =>
                      versionAction("Updating approval", "design/versions/" + selected.id, "PATCH", {
                        approval_status: selected.approval_status === "approved" ? "draft" : "approved",
                      })
                    }
                  >
                    <Check /> {selected.approval_status === "approved" ? "Unapprove" : "Approve"}
                  </button>
                  <a download href={selected.image_url}>
                    <Download /> Download
                  </a>
                  {selected.mask_url && (
                    <a download href={selected.mask_url}>
                      <Download /> Mask
                    </a>
                  )}
                </div>
                <button
                  onClick={() => {
                    if (confirm("Permanently delete this version? Child versions must be removed first."))
                      versionAction("Deleting version", "design/versions/" + selected.id, "DELETE", { confirm: true });
                  }}
                >
                  <Trash2 /> Delete version
                </button>
                {diff && (
                  <div className="design-banner">
                    <b>Pixel comparison</b>
                    <small>
                      Identical file: {diff.diff.sha_equal ? "Yes" : "No"} · Changed pixels:{" "}
                      {diff.diff.changed_pixels.toLocaleString()} · Mean absolute difference:{" "}
                      {diff.diff.mean_absolute_difference}
                      <br />
                      <Info size={12} /> Deterministic pixel difference, not an AI quality score.
                    </small>
                  </div>
                )}
              </>
            )}
          </section>
        </div>
      )}
      {status && (
        <small className="tip">
          Creative storage: {status.design_storage} · Limit {Math.round(status.max_bytes / 1048576)} MB ·
          Mode A remains the default.
        </small>
      )}
    </main>
  );
}
