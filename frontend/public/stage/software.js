// Orthographic triangle renderer for devices without WebGL 2.
let canvas, ctx, buffer, depth;
export function init(c, mesh) {
  canvas = c;
  ctx = c.getContext("2d");
  for (const m of mesh) {
    const g = m.geometry,
      att = g.attributes,
      l = att.position.count;
    m.screen = new Float32Array(l * 7);
    if (!m.tex) continue;
    const im = m.tex.image,
      b = document.createElement("canvas");
    b.width = im.width;
    b.height = im.height;
    const ct = b.getContext("2d", { willReadFrequently: true });
    ct.drawImage(im, 0, 0);
    m.cpuTex = ct.getImageData(0, 0, b.width, b.height);
  }
}
export function draw(mesh, W, H, scale, [X, Y], el, az, ox, oy, moving) {
  const factor = Math.min(moving ? 1 : 2.25, (moving ? 630 : 1770) / H);
  let w = Math.ceil(W * factor),
    h = Math.ceil(H * factor);
  if (canvas.width !== w || canvas.height !== h || !buffer) {
    canvas.width = w;
    canvas.height = h;
    buffer = ctx.createImageData(w, h);
    depth = new Float32Array(w * h);
  }
  const out = buffer.data;
  out.fill(0);
  depth.fill(-3);
  const p = Math.sin(az),
    q = Math.cos(az),
    s = Math.sin(el),
    c = Math.cos(el);
  scale *= factor;
  X *= factor;
  Y *= factor;
  for (let m of mesh) {
    const g = m.geometry,
      att = g.attributes,
      v = att.position.array,
      n = att.normal.array,
      idx = g.index.array,
      uv = att.uv.array,
      clr = att.color.array,
      a = m.screen,
      tex = m.cpuTex,
      base = m.tint;
    for (let i = 0, j = 0; i < v.length; i += 3, j += 7) {
      let rz = v[i + 2] * q - v[i] * p,
        ry = v[i + 1] - oy;
      a[j] = X + (v[i] * q + v[i + 2] * p - ox) * scale;
      a[j + 1] = Y - (ry * c - rz * s) * scale;
      a[j + 2] = ry * s + rz * c;
      let nx = n[i] * q + n[i + 2] * p,
        t = n[i + 2] * q - n[i] * p,
        ny = n[i + 1] * c - t * s,
        nz = n[i + 1] * s + t * c;
      if (nz < 0) {
        nx = -nx;
        ny = -ny;
        nz = -nz;
      }
      const skin = m.name === "Head" || m.name === "Porcelain";
      let d = -0.608 * nx + 0.51 * ny + 0.608 * nz,
        f = 0.912 * nx + 0.321 * ny + 0.251 * nz;
      let light =
        0.447 + 0.622 * Math.max(0, d) + 0.208 * Math.max(0, f) + 0.069 * ny;
      if (skin)
        light =
          0.498 +
          0.528 * Math.max(0, (d + 0.31) / 1.31) +
          0.163 * Math.max(0, f) +
          0.043 * ny;
      if (m.name === "Eyes") light = 0.75 + 0.37 * light;
      let ao = Math.pow(clr[i], skin ? 0.506 : 0.69);
      let fold =
        m.silk
          ? Math.max(
              0,
              Math.sin(uv[i] * 38 + uv[i + 1] * 4.5) * 0.5 +
                Math.sin(uv[i] * 17 - uv[i + 1] * 11) * 0.5,
            )
          : 0;
      light *= 1 - 0.055 * fold;
      a[j + 3] = light * ao;
      a[j + 5] = skin ? light * Math.pow(clr[i + 1], 0.535) : a[j + 3];
      a[j + 6] = skin ? light * Math.pow(clr[i + 2], 0.535) : a[j + 3];
      let r = Math.max(0, -0.394 * nx + 0.198 * ny + 0.897 * nz),
        sh = Math.max(0, 0.797 * nx + 0.156 * ny + 0.603 * nz);
      let g1 = r > 0.74 ? Math.pow(r, 31) : 0,
        g2 = sh > 0.75 ? Math.pow(sh, 33) : 0;
      a[j + 4] =
        (g1 + 0.73 * g2) *
          (m.name === "Gold" ? 109 : m.silk ? 39 : 15) *
          ao *
          (1 - 0.18 * fold) +
        Math.max(0, nx * 0.68 + ny * 0.71 - nz * 0.56) ** 2 * 33 * ao;
    }
    for (let i = 0; i < idx.length; i += 3) {
      const I = idx[i],
        J = idx[i + 1],
        K = idx[i + 2],
        l = I * 7,
        r = J * 7,
        b = K * 7,
        x0 = a[l],
        x1 = a[r],
        x2 = a[b],
        y0 = a[l + 1],
        y1 = a[r + 1],
        y2 = a[b + 1],
        xlo = Math.max(0, Math.ceil(Math.min(x0, x1, x2))),
        xhi = Math.min(w - 1, Math.floor(Math.max(x0, x1, x2))),
        ylo = Math.max(0, Math.ceil(Math.min(y0, y1, y2))),
        yhi = Math.min(h - 1, Math.floor(Math.max(y0, y1, y2)));
      if (xlo > xhi || ylo > yhi) continue;
      const det = (x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0);
      if (!det) continue;
      const dx = (y2 - y0) / det,
        dy = (x0 - x2) / det,
        ex = (y0 - y1) / det,
        ey = (x1 - x0) / det;
      for (let y = ylo; y <= yhi; y++) {
        let u = (xlo - x0) * dx + (y - y0) * dy,
          f = (xlo - x0) * ex + (y - y0) * ey;
        for (let x = xlo; x <= xhi; x++, u += dx, f += ex) {
          const g = 1 - u - f;
          if (u < -0.00001 || f < -0.00001 || g < -0.00001) continue;
          const off = y * w + x,
            z = a[l + 2] * g + a[r + 2] * u + a[b + 2] * f;
          if (z <= depth[off]) continue;
          depth[off] = z;
          let shade = a[l + 3] * g + a[r + 3] * u + a[b + 3] * f,
            shine = a[l + 4] * g + a[r + 4] * u + a[b + 4] * f,
            cr = base.r * 255,
            cg = base.g * 255,
            cb = base.b * 255;
          if (tex) {
            let U = uv[I * 2] * g + uv[J * 2] * u + uv[K * 2] * f,
              V = uv[I * 2 + 1] * g + uv[J * 2 + 1] * u + uv[K * 2 + 1] * f;
            let ptr =
              4 *
              ((((V - Math.floor(V)) * tex.height) | 0) * tex.width +
                (((U - Math.floor(U)) * tex.width) | 0));
            cr = tex.data[ptr];
            cg = tex.data[ptr + 1];
            cb = tex.data[ptr + 2];
          }
          out[off * 4] = cr * shade + shine;
          out[off * 4 + 1] =
            cg * (a[l + 5] * g + a[r + 5] * u + a[b + 5] * f) + shine * 0.75;
          out[off * 4 + 2] =
            cb * (a[l + 6] * g + a[r + 6] * u + a[b + 6] * f) + shine * 0.72;
          out[off * 4 + 3] = 255;
        }
      }
    }
  }
  ctx.putImageData(buffer, 0, 0);
}
