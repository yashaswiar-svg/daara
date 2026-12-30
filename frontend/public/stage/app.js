import * as T from "./lib/three.module.min.js";
import { GLTFLoader } from "./lib/GLTFLoader.js";
const $ = (id) => document.getElementById(id),
  stage = $("stage"),
  box = $("canvasWrap"),
  shadow = document.createElement("div");
shadow.id = "shadow";
box.append(shadow);
const { sin, cos, PI, min, max, exp } = Math,
  clamp = (x, a, b) => min(max(x, a), b),
  smooth = (a, b, x) => {
    let v = clamp((x - a) / (b - a), 0, 1);
    return v * v * (3 - 2 * v);
  };
const params = new URLSearchParams(location.search),
  uid = params.get("id") || "sample",
  custom = /^[0-9a-f]{32}$/.test(uid);
const drapes = [
    "nivi", "seedha", "atpoure", "nauvari", "madisar", "coorgi", "mekhela",
    "kunbi", "dhoti_modern", "kappulu", "rajrani", "surti", "mundum",
    "santhali", "pant_style",
  ],
  drape = drapes.includes(params.get("style")) ? params.get("style") : "nivi",
  front = ["seedha", "atpoure", "coorgi", "kunbi", "kappulu", "rajrani", "surti", "santhali"].includes(drape);
const api = "/api/photos/" + (custom ? uid : "sample"),
  isCustomGlb = params.get("source") === "custom";
let customGlbMode = isCustomGlb;
let pbrLights = [];
const fabricPresets = {
  silk: [0.85, 0.32, 1.0],
  cotton: [0.18, 0.78, 1.0],
  chiffon: [0.35, 0.48, 0.88],
  georgette: [0.28, 0.62, 0.94],
  organza: [0.65, 0.38, 0.84],
  banarasi: [0.92, 0.28, 1.0],
  kanjivaram: [0.95, 0.26, 1.0],
  linen: [0.15, 0.82, 1.0],
  satin: [1.0, 0.18, 1.0],
  net: [0.25, 0.55, 0.78],
  crepe: [0.42, 0.52, 1.0],
  tissue: [1.05, 0.22, 0.92],
};
let fabricId = fabricPresets[params.get("fabric")] ? params.get("fabric") : "silk";
if ($("fabricPreset")) {
  $("fabricPreset").value = fabricId;
  $("fabricPreset").onchange = () => {
    fabricId = $("fabricPreset").value;
    const [sh, rg, op] = fabricPresets[fabricId] || fabricPresets.silk;
    for (const m of mesh) {
      if (m.material?.uniforms?.fabricSheen) {
        m.material.uniforms.fabricSheen.value = sh;
        m.material.uniforms.fabricRough.value = rg;
        m.material.uniforms.fabricOpacity.value = op;
      }
    }
    dirty = true;
  };
}
let meta = null;
let mixer = null;
let poseMode = "natural";
if ($("posePreset")) {
  $("posePreset").onchange = () => {
    poseMode = $("posePreset").value;
    if (mixer) {
      const act = mixer.clipAction(model.animations?.[0] || mixer._actions?.[0]?.getClip());
      if (act) act.paused = poseMode === "static";
    }
    if (model) {
      const chest = model.getObjectByName("Chest");
      if (chest) chest.rotation.z = poseMode === "catalogue" ? 0.045 : 0.0;
    }
    dirty = true;
  };
}
let lightMode = Number(params.get("light") ?? 0);
if (![0, 1, 2].includes(lightMode)) lightMode = 0;
if ($("lighting")) {
  $("lighting").value = String(lightMode);
  $("lighting").onchange = () => {
    lightMode = Number($("lighting").value);
    if (customGlbMode && pbrLights.length >= 4) {
      const [hemi, key, fill, rim] = pbrLights;
      if (lightMode === 0) {
        hemi.intensity = 1.45; key.intensity = 1.6; fill.intensity = 0.95; rim.intensity = 0.65;
        key.color.setHex(0xffffff);
      } else if (lightMode === 1) {
        hemi.intensity = 1.25; key.intensity = 2.1; fill.intensity = 0.85; rim.intensity = 1.05;
        key.color.setHex(0xfff7ed);
      } else {
        hemi.intensity = 1.5; key.intensity = 2.3; fill.intensity = 1.1; rim.intensity = 0.8;
        key.color.setHex(0xfffaf0);
      }
    }
    for (const m of mesh) {
      if (m.material?.uniforms?.lightMode)
        m.material.uniforms.lightMode.value = lightMode;
    }
    dirty = true;
  };
}
$("drape").value = drape;
$("drape").onchange = () => {
  params.set("style", $("drape").value);
  params.delete("part");
  params.delete("source");
  const vals = Object.values(body);
  params.set("fit", [...vals.slice(0, 4), tone, ...vals.slice(4)].join(","));
  location.replace("?" + params);
};
const tags = {
  Pallu: {
    p: [0.33, 0.498, -0.136],
    target: [0.204, 0.493, -0.212],
    angle: 3.48,
    zoom: 2.35,
    text: "The decorative end falls over the left shoulder, with a row of paisleys above the tassels.",
  },
  Body: {
    p: [-0.127, 0.662, 0.132],
    target: [-0.064, 0.57, 0.16],
    angle: 0.22,
    zoom: 2.2,
    text: "Small gold floral motifs, called butis, repeat across the main fabric and front pleats.",
  },
  Border: {
    p: [-0.112, 0.077, 0.22],
    target: [0, 0.18, 0.22],
    angle: 0,
    zoom: 2.67,
    text: "A continuous band of gold flowers and leaves follows the folds along the hem.",
  },
};
if (front) {
  Object.assign(tags.Body, {
    p: [0.135, 0.582, 0.11],
    target: [0.106, 0.58, 0.12],
    angle: -0.28,
  });
}
const drapeText = {
  nivi: "Left shoulder · back pallu",
  seedha: "Right shoulder · front pallu",
  atpoure: "Left shoulder · front fan pleats",
  nauvari: "Nine-yard-inspired pleats · diagonal sash",
};
if (drape === "seedha")
  Object.assign(tags.Pallu, {
    p: [-0.14, 0.49, 0.217],
    target: [-0.076, 0.52, 0.205],
    angle: -0.12,
    zoom: 2.28,
    text: "The decorative end crosses the right shoulder and hangs in front in this Gujarat-inspired preview.",
  });
if (drape === "atpoure")
  Object.assign(tags.Pallu, {
    p: [0.16, 0.51, 0.2],
    target: [0.08, 0.52, 0.19],
    angle: -0.18,
    zoom: 2.25,
    text: "Illustrative front fan of pleats over the left shoulder, inspired by Bengali atpoure draping.",
  });
if (drape === "nauvari")
  Object.assign(tags.Pallu, {
    p: [-0.08, 0.62, 0.18],
    target: [0.04, 0.68, 0.16],
    angle: -0.25,
    zoom: 2.1,
    text: "Illustrative diagonal shoulder sash and gathered pleats; not a full nine-yard dhoti wrap.",
  });
document.querySelector(".subtitle").textContent = drapeText[drape];
const limits = {
    Height: [146, 188, 165],
    Bust: [76, 116, 90],
    Waist: [60, 102, 74],
    Hips: [84, 128, 98],
    Shoulder: [32, 50, 40],
    Sleeve: [18, 34, 25],
  },
  body = {};
const tones = ["#edc9a5", "#daaa82", "#c18d66", "#975f42", "#653e2e"],
  toneNames = ["Light", "Honey", "Warm", "Deep", "Dark"];
let tone = 2,
  inch = false,
  show = true,
  selected = "Pallu",
  spin = false,
  model,
  mesh = [],
  renderer,
  software,
  canvas,
  frame = 0,
  dirty = true,
  viewW,
  viewH,
  camera,
  scene,
  scale,
  xy,
  focus = null,
  grab = null,
  interacted = false,
  pausedAt = 0,
  az = -0.095,
  el = 0.057,
  zoom = 1,
  offsetX = 0,
  offsetY = 0.84,
  dAz = az,
  dEl = el,
  dZoom = zoom,
  dX = offsetX,
  dY = offsetY;
const press = (el, val) =>
  el.setAttribute("aria-pressed", val ? "true" : "false");
for (let [name, [low, high, def]] of Object.entries(limits)) {
  let row = document.createElement("div");
  body[name] = def;
  row.innerHTML =
    '<div class="meters"><label for="' +
    name +
    '">' +
    name +
    '</label><output for="' +
    name +
    '" id="' +
    name +
    'Out"></output></div><input id="' +
    name +
    '" type="range" min="' +
    low +
    '" max="' +
    high +
    '" value="' +
    def +
    '">';
  $("measure").append(row);
  $(name).oninput = (e) => {
    body[name] = +e.target.value;
    paintMeasures();
    shape();
  };
}
function fitURL() {
  return (
    api +
    "/model/" +
    drape +
    "?" +
    Object.entries(body)
      .map(([k, v]) => k.toLowerCase() + "=" + v)
      .join("&")
  );
}
function paintMeasures() {
  press($("cm"), !inch);
  press($("inch"), inch);
  $("downloadFit").href = fitURL();
  for (let [key, num] of Object.entries(body)) {
    let [lo, hi] = limits[key];
    $(key).value = num;
    $(key).style.setProperty("--p", ((num - lo) / (hi - lo)) * 100 + "%");
    let str = inch ? (num / 2.54).toFixed(1) + " in" : num + " cm";
    $(key + "Out").textContent = str;
    $(key).setAttribute("aria-valuetext", str);
  }
}
$("cm").onclick = () => {
  inch = false;
  paintMeasures();
};
$("inch").onclick = () => {
  inch = true;
  paintMeasures();
};
paintMeasures();
tones.forEach((hex, i) => {
  let b = document.createElement("button");
  b.style.setProperty("--c", hex);
  b.innerHTML = icons.Check;
  b.setAttribute("aria-label", toneNames[i] + " skin tone");
  b.onclick = () => setTone(i);
  $("tones").append(b);
});
function setTone(i) {
  tone = i;
  Array.from($("tones").children).forEach((b, k) => press(b, k === i));
  if (model) {
    for (const m of mesh)
      if (m.name === "Porcelain" || m.name === "Head")
        m.tint.set(tones[i]).convertLinearToSRGB();
  }
  dirty = true;
}
setTone(2);
for (let name of ["Pallu", "Border", "Body"]) {
  let tab = document.createElement("button");
  tab.innerHTML =
    '<span class="pattern ' + name.toLowerCase() + '"></span>' + name;
  tab.onclick = () => select(name);
  $("tabs").append(tab);
  let pin = document.createElement("button");
  pin.className = "pin";
  pin.innerHTML = "<span>" + name + "</span>";
  pin.title = "Focus on " + name.toLowerCase();
  pin.onclick = () => go(name);
  pin.hidden = true;
  $("points").append(pin);
  Object.assign(tags[name], { tab, pin });
}
function select(name) {
  selected = name;
  for (let [k, t] of Object.entries(tags)) {
    press(t.pin, k === name);
    press(t.tab, k === name);
  }
  $("partTitle").textContent = name;
  $("partText").textContent = tags[name].text;
  $("fabric").firstElementChild.className = "pattern " + name.toLowerCase();
  $("locate").innerHTML = icons.Scan + "Focus on " + name.toLowerCase();
  dirty = true;
}
select("Pallu");
$("fabric").onclick = () => {
  $("dt").textContent = selected;
  $("big").innerHTML =
    '<div class="pattern ' + selected.toLowerCase() + '"></div>';
  $("swatch").showModal();
};
$("close").onclick = () => $("swatch").close();
$("swatch").onclick = (e) => {
  if (e.target === $("swatch")) $("swatch").close();
};
$("locate").onclick = () => go(selected);
function toggleSpin(flag) {
  spin = flag;
  press($("spin"), spin);
  $("spin").innerHTML = icons[flag ? "Pause" : "Play"] + "360°";
  if (flag) {
    dZoom = 1;
    dY = 0.84;
    dX = 0;
    dEl = 0.05;
    dAz = az;
    focus = null;
  }
  dirty = true;
}
function touch() {
  interacted = true;
  toggleSpin(false);
  focus = null;
  dirty = true;
}
function near(a) {
  return az + Math.atan2(sin(a - az), cos(a - az));
}
function go(k) {
  touch();
  select(k);
  let t = tags[k];
  focus = k;
  dAz = near(t.angle);
  dEl = 0.038;
  dZoom = t.zoom;
  let p = adjust(...t.target);
  dX = p[0] * cos(dAz) + p[2] * sin(dAz);
  dY = p[1] - 0.02;
}
function home() {
  touch();
  dAz = near(-0.095);
  dEl = 0.057;
  dZoom = 1;
  dX = 0;
  dY = 0.84;
  interacted = false;
}
function zoomBy(k) {
  touch();
  dZoom = clamp(dZoom * k, 0.8, 3.7);
  if (dZoom < 1.1) {
    dX = 0;
    dY = 0.84;
  }
}
$("home").onclick = home;
function updateViewButtons() {
  const deg = ((Math.round((az * 180) / PI) % 360) + 360) % 360;
  if ($("angleReadout")) $("angleReadout").textContent = deg + "°";
  const nearDeg = (target) => {
    const d = Math.abs((((deg - target) % 360) + 540) % 360 - 180);
    return d < 18 && !spin && !focus;
  };
  if ($("viewFront")) press($("viewFront"), nearDeg(0));
  if ($("viewLeft")) press($("viewLeft"), nearDeg(90));
  if ($("viewBack")) press($("viewBack"), nearDeg(180));
  if ($("viewRight")) press($("viewRight"), nearDeg(270));
}
function setViewAngle(deg) {
  touch();
  dZoom = 1;
  dX = 0;
  dY = 0.84;
  dEl = 0.04;
  dAz = near((deg * PI) / 180);
}
if ($("viewFront")) $("viewFront").onclick = () => setViewAngle(0);
if ($("viewLeft")) $("viewLeft").onclick = () => setViewAngle(90);
if ($("viewSide")) $("viewSide").onclick = () => setViewAngle(90);
if ($("viewBack")) $("viewBack").onclick = () => setViewAngle(180);
if ($("viewRight")) $("viewRight").onclick = () => setViewAngle(270);
if ($("snapshot")) {
  $("snapshot").onclick = () => {
    if (!canvas) return;
    if (renderer) renderer.render(scene, camera);
    const link = document.createElement("a");
    link.download = "Dhaaga-" + drape + "-preview.png";
    link.href = canvas.toDataURL("image/png");
    link.click();
  };
}
$("spin").onclick = () => {
  interacted = true;
  toggleSpin(!spin);
};
$("less").onclick = () => zoomBy(1 / 1.23);
$("more").onclick = () => zoomBy(1.23);
$("labels").onclick = () => {
  show = !show;
  press($("labels"), show);
  dirty = true;
};
$("reset").onclick = () => {
  home();
  if (hasFace) removePortrait();
  for (let [key, t] of Object.entries(limits)) body[key] = t[2];
  inch = false;
  paintMeasures();
  shape();
  setTone(2);
  select("Pallu");
  show = true;
  press($("labels"), true);
};
function setFullscreenUI(full) {
  stage.classList.toggle("full", full);
  $("expand").innerHTML = icons[full ? "Minimize" : "Maximize"];
  $("expand").title = full ? "Exit full screen" : "Full screen preview";
  $("expand").setAttribute("aria-label", $("expand").title);
  document.body.style.overflow = full ? "hidden" : "";
  resize();
}
$("expand").onclick = async () => {
  const active = Boolean(document.fullscreenElement) || stage.classList.contains("full");
  if (!active && stage.requestFullscreen) {
    try {
      await stage.requestFullscreen();
      return;
    } catch (_) {
      /* fall back to CSS fullscreen inside restricted iframes */
    }
  } else if (active && document.fullscreenElement) {
    try {
      await document.exitFullscreen();
      return;
    } catch (_) {
      /* fall back below */
    }
  }
  setFullscreenUI(!active);
};
document.addEventListener("fullscreenchange", () => {
  setFullscreenUI(document.fullscreenElement === stage);
});
document.addEventListener("keydown", (e) => {
  if (
    e.key === "Escape" &&
    !$("swatch").open &&
    stage.classList.contains("full")
  )
    $("expand").click();
});
box.onkeydown = (e) => {
  if (
    [
      "ArrowRight",
      "ArrowLeft",
      "ArrowDown",
      "ArrowUp",
      "Home",
      "+",
      "-",
      "=",
    ].includes(e.key)
  ) {
    touch();
    e.preventDefault();
    if (e.key === "Home") home();
    else if (e.key === "ArrowLeft" || e.key === "ArrowRight")
      dAz += e.key === "ArrowLeft" ? -0.32 : 0.32;
    else if (e.key.startsWith("Arrow"))
      dEl = clamp(dEl + (e.key === "ArrowDown" ? -0.1 : 0.1), -0.29, 0.32);
    else zoomBy(e.key === "-" ? 0.84 : 1.19);
  }
};
const pts = new Map();
let pinch = 0;
box.onpointerdown = (e) => {
  touch();
  box.setPointerCapture(e.pointerId);
  pts.set(e.pointerId, [e.clientX, e.clientY]);
  dAz = az;
  dEl = el;
  dX = offsetX;
  dY = offsetY;
  dZoom = zoom;
  pinch = 0;
};
box.onpointermove = (e) => {
  if (!pts.has(e.pointerId)) return;
  const [x, y] = pts.get(e.pointerId);
  pts.set(e.pointerId, [e.clientX, e.clientY]);
  if (pts.size === 2) {
    let [a, b] = [...pts.values()];
    let d = Math.hypot(a[0] - b[0], a[1] - b[1]);
    if (pinch > 0) zoomBy(d / pinch);
    pinch = d;
    return;
  }
  if (e.shiftKey) {
    dX = clamp(dX - (e.clientX - x) / scale, -0.5, 0.5);
  } else dAz += ((e.clientX - x) * 4.5) / viewW;
  if (zoom > 1.18) dY = clamp(dY + (e.clientY - y) / scale, 0.05, 1.65);
  else dEl = clamp(dEl + (e.clientY - y) * 0.0035, -0.35, 0.37);
  dirty = true;
};
box.onpointerup =
  box.onpointercancel =
  box.onlostpointercapture =
    (e) => {
      pts.delete(e.pointerId);
      pinch = 0;
    };
box.addEventListener(
  "wheel",
  (e) => {
    if (
      viewW < 640 &&
      !e.ctrlKey &&
      !stage.classList.contains("full") &&
      innerWidth < 1001
    )
      return;
    e.preventDefault();
    zoomBy(exp(-clamp(e.deltaY, -100, 100) * 0.002));
  },
  { passive: false },
);
function adjust(x, y, z) {
  const chest = exp(-(((y - 1.226) / 0.114) ** 2)),
    hip = exp(-(((y - 0.836) / 0.171) ** 2)),
    waist = exp(-(((y - 1.022) / 0.102) ** 2));
  const shoulder = exp(-(((y - 1.31) / 0.088) ** 2));
  const b = (body.Bust - 90) / 90,
    w = (body.Waist - 74) / 74,
    h = (body.Hips - 98) / 98,
    s = (body.Shoulder - 40) / 40,
    sl = (body.Sleeve - 25) / 25;
  let delta =
    (b * chest + w * waist + h * hip) * 0.88 * (1 - smooth(1.27, 1.395, y)) +
    s * 0.42 * shoulder;
  let hand =
    smooth(0.175, 0.28, Math.abs(x)) *
    (1 - smooth(1.18, 1.38, y)) *
    smooth(0.56, 0.72, y);
  let add =
    Math.sign(x) *
    hand *
    (0.167 * h * hip + 0.129 * b * chest + 0.145 * w * waist + 0.025 * h);
  return [
    x * (1 + delta * (1 - hand)) + add,
    y +
      (clamp(y / 1.43, 0, 1) - 0.5) * (body.Height - 165) * 0.01 -
      sl * 0.055 * hand,
    z * (1 + delta * 0.92 * (1 - hand)),
  ];
}
function shape() {
  if (!model || customGlbMode) return;
  for (const obj of mesh) {
    let g = obj.geometry,
      raw = obj.base,
      t = g.attributes.position;
    for (let j = 0; j < t.count; j++) {
      const i = j * 3;
      t.setXYZ(j, ...adjust(raw[i], raw[i + 1], raw[i + 2]));
    }
    t.needsUpdate = true;
    obj.frustumCulled = false;
  }
  dirty = true;
}
function resize() {
  viewW = box.clientWidth;
  viewH = box.clientHeight;
  if (!model) return;
  if (renderer) {
    renderer.setPixelRatio(min(devicePixelRatio, 2));
    renderer.setSize(viewW, viewH, false);
  }
  dirty = true;
}
new ResizeObserver(resize).observe(box);
function layout() {
  let small = viewW < 490,
    top = small ? 45 : 29,
    bottom = small ? 90 : 106,
    fit = min(
      (viewH - top - bottom) / 1.77,
      viewW / 0.99,
      (viewH - 10 - bottom) / ((1.67 * body.Height) / 165),
    );
  scale = fit * zoom;
  xy = [viewW / 2, viewH / 2 + (top - bottom) / 2];
  if (camera.isPerspectiveCamera) {
    const aspect = max(0.1, viewW / max(1, viewH));
    camera.aspect = aspect;
    const dist = 3.85 / zoom;
    camera.position.set(0, 0, dist);
    camera.lookAt(0, 0, 0);
  } else {
    camera.left = -xy[0] / scale;
    camera.right = (viewW - xy[0]) / scale;
    camera.top = xy[1] / scale;
    camera.bottom = -(viewH - xy[1]) / scale;
  }
  camera.updateProjectionMatrix();
  if (customGlbMode) {
    // Frame custom GLB cleanly head-to-feet in PerspectiveCamera without shifting the normalized center.
    model.rotation.set(el, az, 0, "XYZ");
    model.position.set(-offsetX, -offsetY * cos(el), -offsetY * sin(el));
    model.updateMatrixWorld();
    return;
  }
  model.rotation.set(el, az, 0, "XYZ");
  model.position.set(-offsetX, -offsetY * cos(el), -offsetY * sin(el));
  model.updateMatrixWorld();
}
function point(x, y, z) {
  let px = x * cos(az) + z * sin(az),
    pz = z * cos(az) - x * sin(az);
  return [
    xy[0] + scale * (px - offsetX),
    xy[1] - scale * ((y - offsetY) * cos(el) - pz * sin(el)),
  ];
}
function overlay() {
  updateViewButtons();
  stage.classList.toggle("zoom", zoom > 1.3);
  if (customGlbMode) {
    shadow.style.cssText =
      "width:" +
      scale * 0.85 +
      "px;height:" +
      scale * 0.1 +
      "px;top:" +
      (viewH * 0.86 - scale * 0.05) +
      "px;left:" +
      (viewW * 0.5 - scale * 0.425) +
      "px";
    $("orbitHint").hidden = interacted || spin || zoom > 1.07;
    for (let t of Object.values(tags)) t.pin.hidden = true;
    return;
  }
  let [cx, cy] = point(0.02, adjust(0, 0.012, 0)[1], 0);
  shadow.style.cssText =
    "width:" +
    scale * 0.91 +
    "px;height:" +
    scale * 0.115 +
    "px;top:" +
    (cy - scale * 0.056) +
    "px;left:" +
    (cx - scale * 0.458) +
    "px";
  $("orbitHint").hidden =
    interacted || spin || body.Height > 171 || zoom > 1.07;
  for (let [k, t] of Object.entries(tags)) {
    const a = cos(az),
      pallu = k === "Pallu",
      fromBack = a < 0;
    let pos = t.p;
    if (!front && pallu && fromBack) pos = [0.26, 0.46, -0.19];
    if (!pallu && fromBack)
      pos = k === "Body" ? [-0.125, 0.64, -0.145] : [-0.11, 0.084, -0.185];
    if (!front && pallu && a > 0.28 && sin(az) > 0.19)
      pos = [0.127, 1.307, 0.096];
    let [x, y] = point(...adjust(...pos)),
      pin = t.pin;
    let left = x < viewW * 0.5;
    let len = clamp(
      (left ? x : viewW - x) - (viewW < 490 ? 76 : 94),
      15,
      viewW * 0.116,
    );
    pin.hidden =
      !show ||
      (front && pallu && fromBack) ||
      zoom > 1.45 ||
      x < 22 ||
      x > viewW - 22 ||
      y < 54 ||
      y > viewH - 80 ||
      Math.abs(a) < 0.36 ||
      (!pallu && k === "Body" && Math.abs(a) < 0.6);
    pin.classList.toggle("l", left);
    pin.style.cssText =
      "left:" + x + "px;top:" + y + "px;--length:" + len + "px";
  }
}
let last = 0;
function animate(now) {
  frame = requestAnimationFrame(animate);
  let dt = min(0.058, (now - last) / 1000);
  last = now;
  if (!model || document.hidden) return;
  if (spin) dAz += dt * 0.57;
  let t = 1 - exp(-dt * (pts.size ? 32 : 8.9)),
    moving = false;
  function lerp(a, b) {
    if (Math.abs(b - a) < 0.00025) return b;
    moving = true;
    return a + (b - a) * t;
  }
  az = lerp(az, dAz);
  el = lerp(el, dEl);
  zoom = lerp(zoom, dZoom);
  offsetX = lerp(offsetX, dX);
  offsetY = lerp(offsetY, dY);
  if (!moving && !dirty && !spin) {
    if (mixer && poseMode !== "static") mixer.update(dt);
    if (!customGlbMode) {
      // Subtle natural blinking pulse every ~3.6 seconds on Eyes mesh.
      const eyeObj = model?.getObjectByName("Eyes");
      if (eyeObj) {
        const phase = (now * 0.001) % 3.6;
        eyeObj.scale.y = poseMode !== "static" && phase > 3.46 ? 0.18 : 1.0;
      }
      const breath = poseMode !== "static" ? sin(now * 0.0018) * 0.002 : 0;
      if (model) {
        if (!mixer) model.position.y = -offsetY * cos(el) + breath;
        if (renderer) renderer.render(scene, camera);
      }
    }
    return;
  }
  if (mixer && poseMode !== "static") mixer.update(dt);
  dirty = moving;
  layout();
  if (renderer) renderer.render(scene, camera);
  else
    software.draw(
      mesh,
      viewW,
      viewH,
      scale,
      xy,
      el,
      az,
      offsetX,
      offsetY,
      moving || pts.size > 0,
    );
  overlay();
}
async function load() {
  const fileURL = customGlbMode ? api + "/model/custom" : api + "/model/" + drape;
  if (custom) {
    const result = await fetch(api);
    if (!result.ok) throw Error("Invalid photo");
    meta = await result.json();
    document.querySelector(".design h2").textContent = meta.name;
    if (meta.product?.url?.startsWith("https://")) {
      const a = document.createElement("a");
      a.className = "stage-shop";
      a.href = meta.product.url;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      a.textContent =
        meta.product.kind === "image"
          ? "Open source image ↗"
          : "View on " + meta.product.store + " ↗";
      document.querySelector(".design").append(a);
    }
    document.querySelector(".eyebrow").textContent = customGlbMode
      ? "Your photo · reconstructed 3D GLB"
      : "Your photo · preview";
    document.body.classList.add("own");
    const styles = document.createElement("style");
    for (const [name, t] of Object.entries(tags)) {
      const source = name.toLowerCase(),
        part = meta.parts[source],
        crop = part.box ? source : "body";
      t.text = part.box
        ? (part.state === "confirmed"
            ? "Reviewed crop. "
            : "Suggested crop. ") + part.tip
        : "This section was hidden. The body fabric fills its place in this preview.";
      styles.textContent +=
        ".own .pattern." +
        source +
        '{background-image:url("' +
        api +
        "/image/" +
        crop +
        "?v=" +
        Number(meta.revision) +
        '");background-size:cover;background-position:center}';
    }
    document.head.append(styles);
    select("Pallu");
  }
  const [gltf, shade] = await Promise.all([
    new GLTFLoader().loadAsync(fileURL),
    customGlbMode ? Promise.resolve("") : fetch("./silk.glsl").then((r) => r.text()),
  ]);
  model = gltf.scene;
  if (customGlbMode) {
    // Normalize any reconstructed GLB to full-body height (~1.65 m) standing at y = 0.
    const box3 = new T.Box3().setFromObject(model);
    const size = new T.Vector3();
    const center = new T.Vector3();
    box3.getSize(size);
    box3.getCenter(center);
    const norm = size.y > 0.001 ? 1.65 / size.y : 1;
    model.scale.setScalar(norm);
    model.position.set(-center.x * norm, -box3.min.y * norm, -center.z * norm);
    const wrapper = new T.Group();
    wrapper.add(model);
    model = wrapper;
    if ($("viewHeading")) $("viewHeading").textContent = "3D Preview · Reconstructed GLB";
    if ($("stageDisclaimer"))
      $("stageDisclaimer").textContent =
        "Rendering an uploaded reconstructed 3D GLB mesh with PBR studio lighting. Full 360° interactive view.";
  } else {
    if ($("viewHeading")) $("viewHeading").textContent = "3D Preview · Avatar";
  }
  if (gltf.animations?.length) {
    mixer = new T.AnimationMixer(model);
    mixer.clipAction(gltf.animations[0]).play();
  }
  scene = new T.Scene();
  scene.add(model);
  if (customGlbMode) {
    camera = new T.PerspectiveCamera(34, 1, 0.05, 30);
    camera.position.z = 3.85;
    const hemi = new T.HemisphereLight(0xfffcf8, 0xcab7a8, 1.35);
    const key = new T.DirectionalLight(0xfff8f0, 2.0);
    key.position.set(-2.5, 3.6, 3.2);
    const fill = new T.DirectionalLight(0xdde8f8, 0.85);
    fill.position.set(2.8, 1.8, 1.5);
    const rim = new T.DirectionalLight(0xffe7d1, 0.9);
    rim.position.set(1.2, 2.6, -2.8);
    pbrLights = [hemi, key, fill, rim];
    scene.add(...pbrLights);
  } else {
    camera = new T.OrthographicCamera(-1, 1, 1, -1, 0.01, 20);
    camera.position.z = 4;
  }
  model.traverse((o) => {
    if (!o.isMesh) return;
    mesh.push(o);
    if (customGlbMode) {
      if (o.material) o.material.side = T.DoubleSide;
      return;
    }
    o.base = o.geometry.attributes.position.array.slice();
    const m = o.material;
    o.tint = m.color.clone().convertLinearToSRGB();
    o.tex = m.map;
    if (m.map) {
      m.map.colorSpace = T.NoColorSpace;
      m.map.anisotropy = 4;
      m.map.needsUpdate = true;
    }
    const silk =
      {
        Blouse: 1,
        Body: 1,
        Sleeve: 1,
        Wrap: 1,
        Pallu: 1,
        Hair: 2,
        Ebony: 2,
        Porcelain: 3,
        Head: 3,
        Eyes: 4,
      }[o.name] || 0;
    o.silk = silk === 1;
    const [fSheen, fRough, fOpacity] = fabricPresets[fabricId] || fabricPresets.silk;
    o.material = new T.ShaderMaterial({
      side: T.DoubleSide,
      transparent: true,
      vertexColors: true,
      uniforms: {
        tint: { value: o.tint },
        pattern: { value: o.tex },
        lightMode: { value: lightMode },
        fabricSheen: { value: fSheen },
        fabricRough: { value: fRough },
        fabricOpacity: { value: fOpacity },
      },
      vertexShader:
        "#include <common>\n#include <skinning_pars_vertex>\nvarying vec2 tex; varying vec3 n;varying vec3 ao;\nvoid main(){\n  tex=uv;\n  ao=color.rgb;\n  vec3 objectNormal=normal;\n  vec3 transformed=position;\n  #include <skinbase_vertex>\n  #include <skinnormal_vertex>\n  #include <skinning_vertex>\n  n=normalMatrix*objectNormal;\n  gl_Position=projectionMatrix*modelViewMatrix*vec4(transformed,1.);\n}",
      fragmentShader:
        "varying vec2 tex; varying vec3 n;varying vec3 ao;uniform vec3 tint;uniform sampler2D pattern;uniform float lightMode;uniform float fabricSheen;uniform float fabricRough;uniform float fabricOpacity;\n" +
        shade +
        "\nvoid main(){vec4 tx=" +
        (m.map ? "texture2D(pattern,tex)" : "vec4(1.0)") +
        ";vec3 a=tint*tx.rgb;float texZari=" +
        (silk === 1 && m.map ? "clamp((1.0-tx.a)/0.75,0.0,1.0)" : "0.0") +
        ";float zariVal=max(" +
        (o.name === "Gold" ? "1.0" : "0.0") +
        ",texZari);float op=" +
        (silk === 1 ? "fabricOpacity" : "1.0") +
        ";gl_FragColor=vec4(studio(a,n,ao," +
        silk +
        ".0,zariVal,tex,lightMode,fabricSheen,fabricRough),op);}",
    });
  });
  canvas = document.createElement("canvas");
  const context = canvas.getContext("webgl2", { alpha: true, antialias: true });
  if (context) {
    renderer = new T.WebGLRenderer({
      canvas,
      context,
      alpha: true,
      antialias: true,
      preserveDrawingBuffer: true,
    });
    if (customGlbMode) {
      renderer.toneMapping = T.ACESFilmicToneMapping;
      renderer.toneMappingExposure = 1.05;
    }
    renderer.setClearColor(0, 0);
  } else {
    software = await import("./software.js");
    software.init(canvas, mesh);
  }
  $("download").href = fileURL;
  $("download").hidden = false;
  $("download").download = customGlbMode ? "Dhaaga-reconstructed.glb" : "Dhaaga-" + drape + ".glb";
  $("downloadFit").href = fitURL();
  $("downloadFit").hidden = customGlbMode;
  $("downloadFit").download = "Dhaaga-" + drape + "-fitted.glb";
  const fit = (params.get("fit") || "").split(",").map(Number);
  if (fit.length >= 5 && fit.slice(0, 5).every(Number.isInteger)) {
    Object.keys(limits).forEach((k, i) => {
      const idx = i < 4 ? i : i + 1;
      if (Number.isInteger(fit[idx]))
        body[k] = clamp(fit[idx], limits[k][0], limits[k][1]);
    });
    tone = clamp(fit[4], 0, 4);
    paintMeasures();
  }
  box.append(canvas);
  if (!customGlbMode) {
    setTone(tone);
    shape();
  }
  resize();
  $("loader").hidden = true;
  requestAnimationFrame(animate);
  registerTools();
  const part = Object.keys(tags).find(
    (k) => k.toLowerCase() === params.get("part"),
  );
  if (part && !customGlbMode) go(part);
  if (!customGlbMode) installPortrait();
  installCustomGlbLoader();
}

function installCustomGlbLoader() {
  const btn = $("loadGlb"),
    input = $("glbFile"),
    note = $("glbNote");
  if (!btn || !input) return;
  if (!custom) {
    btn.disabled = false;
    btn.onclick = () => {
      note.textContent = "Analyse or select a photo first, then load its reconstructed .glb model.";
    };
    return;
  }
  btn.onclick = () => input.click();
  input.onchange = async () => {
    const file = input.files?.[0];
    if (!file) return;
    btn.disabled = true;
    note.textContent = "Validating and uploading .glb…";
    try {
      const fd = new FormData();
      fd.append("model_file", file);
      const res = await fetch(api + "/model/custom", { method: "POST", body: fd });
      const data = await res.json();
      if (!res.ok) throw Error(data.detail || "Invalid GLB file.");
      params.set("source", "custom");
      location.replace("?" + params);
    } catch (e) {
      note.textContent = e.message || "Could not load this GLB.";
    } finally {
      btn.disabled = false;
      input.value = "";
    }
  };
}
load().catch((e) => {
  console.error(e);
  $("loader").innerHTML =
    '<span>Could not load the model.</span><button class="primary" onclick="location.reload()">Try again</button>';
});

function registerTools() {
  const mc = document.modelContext?.registerTool
    ? document.modelContext
    : navigator.modelContext;
  if (!mc || typeof mc.registerTool !== "function") return;
  const life = new AbortController();
  window.addEventListener(
    "pagehide",
    (e) => {
      if (!e.persisted) life.abort();
    },
    { once: true },
  );
  const register = (name, description, properties, required, act) => {
    const inputSchema = {
      type: "object",
      properties,
      required,
      additionalProperties: false,
    };
    const execute = async (input) => {
      if (
        !input ||
        typeof input !== "object" ||
        Array.isArray(input) ||
        Object.keys(input).some((k) => !Object.hasOwn(properties, k)) ||
        required.some((k) => !(k in input))
      )
        throw Error("Check the requested fields.");
      for (let [k, v] of Object.entries(input)) {
        const p = properties[k];
        if (p.enum && !p.enum.includes(v)) throw Error("Unknown " + k);
        if (
          p.type === "integer" &&
          (!Number.isInteger(v) || v < p.minimum || v > p.maximum)
        )
          throw Error("Out of range: " + k);
      }
      act(input);
      await new Promise((resolve) => {
        let i = 0;
        function settle() {
          if (++i > 100 || (!dirty && i > 2)) resolve();
          else requestAnimationFrame(settle);
        }
        requestAnimationFrame(settle);
      });
      return {
        saree: meta?.name || "Crimson and gold",
        drape,
        view: focus || "overview",
        angle: Math.round((az * 180) / Math.PI + 3600) % 360,
        measurements_cm: { ...body },
        fit: "approximate",
      };
    };
    try {
      Promise.resolve(
        mc.registerTool(
          { name, description, inputSchema, execute },
          { signal: life.signal },
        ),
      ).catch(console.warn);
    } catch (e) {
      console.warn(e);
    }
  };
  register(
    "show_saree_detail",
    "Rotate and zoom the current 3D saree to inspect a named fabric section, or return to the full model.",
    { part: { type: "string", enum: ["Pallu", "Body", "Border", "Overview"] } },
    ["part"],
    ({ part }) => (part === "Overview" ? home() : go(part)),
  );
  register(
    "rotate_mannequin",
    "Set the 3D mannequin viewing angle in degrees, with 0 at the front and 180 at the back.",
    { degrees: { type: "integer", minimum: 0, maximum: 360 } },
    ["degrees"],
    ({ degrees }) => {
      home();
      dAz = near((degrees * PI) / 180);
    },
  );
  const props = Object.fromEntries(
    Object.entries(limits).map(([k, [lo, hi]]) => [
      k.toLowerCase(),
      {
        type: "integer",
        minimum: lo,
        maximum: hi,
        description: k + " in centimetres",
      },
    ]),
  );
  register(
    "adjust_mannequin",
    "Change one or more mannequin measurements in cm. These approximate the silhouette only.",
    props,
    [],
    (input) => {
      if (!Object.keys(input).length) throw Error("Specify a measurement.");
      home();
      for (const [k, v] of Object.entries(input))
        body[k[0].toUpperCase() + k.slice(1)] = v;
      shape();
      paintMeasures();
    },
  );
}

// Optional appearance layer. Transfer aligned portrait colours to head vertices.
// This changes neither the shared base geometry nor the exported file.
let hasFace = false,
  removePortrait = () => {};
function installPortrait() {
  const head = mesh.find((o) => o.name === "Head"),
    colors = head.geometry.attributes.color,
    initial = colors.array.slice();
  const picker = $("faceFile"),
    btn = $("portrait"),
    note = $("faceNote"),
    help = note.textContent;
  removePortrait = () => {
    colors.array.set(initial);
    colors.needsUpdate = true;
    dirty = true;
    hasFace = false;
    btn.textContent = "Try a portrait";
    note.textContent = help;
    home();
  };
  btn.onclick = () => (hasFace ? removePortrait() : picker.click());
  picker.onchange = async () => {
    const file = picker.files[0];
    if (!file) return;
    btn.disabled = true;
    note.textContent = "Aligning portrait locally…";
    try {
      const form = new FormData();
      form.append("photo", file);
      const result = await fetch("/api/portrait", {
        method: "POST",
        body: form,
      });
      if (!result.ok) throw Error((await result.json()).detail);
      const image = await createImageBitmap(await result.blob()),
        c = document.createElement("canvas");
      c.width = image.width;
      c.height = image.height;
      const ctx = c.getContext("2d");
      ctx.drawImage(image, 0, 0);
      image.close();
      const buf = ctx.getImageData(0, 0, 400, 440).data;
      const ref = [0, 0, 0];
      let count = 0;
      for (let y = 178; y < 218; y++)
        for (let x = 90; x < 306; x++)
          if (Math.abs(x - 200) > 63) {
            for (let j = 0; j < 3; j++) ref[j] += buf[(y * 400 + x) * 4 + j];
            count++;
          }
      for (let j = 0; j < 3; j++) ref[j] = Math.max(25, ref[j] / count);
      const nearest = tones
        .map((hex, i) => [i, Math.abs(parseInt(hex.slice(1, 3), 16) - ref[0])])
        .sort((a, b) => a[1] - b[1])[0][0];
      setTone(nearest);
      for (let i = 0; i < head.base.length; i += 3) {
        const y = head.base[i + 1] * 100 - 144.56,
          z = head.base[i + 2] * 100;
        const x = (head.base[i] * 100 - 1.58) * 0.985 - z * 0.171 - 0.035 * y;
        const height = y + 0.035 * x + 0.018 * z;
        const u = Math.round(200 + x * 24.4),
          v = Math.round(145 - (height - 9.85) * 24.4);
        if (u < 1 || v < 1 || u >= 399 || v >= 439) continue;
        const w =
          smooth(5, 8, z) *
          (1 -
            smooth(0.79, 1.04, Math.hypot((u - 200) / 163, (v - 204) / 190)));
        for (let j = 0; j < 3; j++) {
          let shade = buf[4 * (400 * v + u) + j] / ref[j];
          colors.array[i + j] =
            initial[i + j] * (1 - w * 0.82) +
            w * 0.82 * clamp(shade ** 1.6, 0.07, 1.55);
        }
      }
      colors.needsUpdate = true;
      dirty = true;
      hasFace = true;
      btn.textContent = "Remove portrait";
      note.textContent =
        "Approximate face texture only. It clears when you leave this view or change drapes.";
      touch();
      dY = 1.435;
      dZoom = 3;
      dX = 0;
      dAz = near(-0.14);
    } catch (e) {
      note.textContent = e.message || "Try a different portrait.";
    } finally {
      btn.disabled = false;
      picker.value = "";
    }
  };
}
