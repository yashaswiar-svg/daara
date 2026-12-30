export function point(event, element, width, height) {
  const rect = element.getBoundingClientRect();
  const x = ((event.clientX - rect.left) / rect.width) * width;
  const y = ((event.clientY - rect.top) / rect.height) * height;
  return [
    Math.round(Math.max(0, Math.min(width - 1, x))),
    Math.round(Math.max(0, Math.min(height - 1, y))),
  ];
}

export function rectangleFrom(start, end) {
  const x = Math.min(start[0], end[0]);
  const y = Math.min(start[1], end[1]);
  return [x, y, Math.max(1, Math.abs(end[0] - start[0])), Math.max(1, Math.abs(end[1] - start[1]))];
}

export function drawDraft(ctx, tool, drag, radius) {
  ctx.clearRect(0, 0, ctx.canvas.width, ctx.canvas.height);
  if (!drag || !drag.points.length) return;
  ctx.strokeStyle = "#8B1E3F";
  ctx.fillStyle = "rgba(139, 30, 63, 0.32)";
  ctx.lineWidth = Math.max(2, radius * 2);
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  const pts = drag.points;
  if (tool === "rectangle" && pts.length > 1) {
    const [x, y, w, h] = rectangleFrom(pts[0], pts[pts.length - 1]);
    ctx.fillRect(x, y, w, h);
    ctx.lineWidth = 2;
    ctx.strokeRect(x, y, w, h);
  } else if (tool === "lasso" && pts.length > 2) {
    ctx.beginPath();
    ctx.moveTo(pts[0][0], pts[0][1]);
    pts.slice(1).forEach(([x, y]) => ctx.lineTo(x, y));
    ctx.closePath();
    ctx.fill();
    ctx.lineWidth = 2;
    ctx.stroke();
  } else if (pts.length === 1) {
    ctx.beginPath();
    ctx.arc(pts[0][0], pts[0][1], radius, 0, Math.PI * 2);
    ctx.fill();
  } else {
    ctx.beginPath();
    ctx.moveTo(pts[0][0], pts[0][1]);
    pts.slice(1).forEach(([x, y]) => ctx.lineTo(x, y));
    ctx.stroke();
  }
}

export async function tintMask(base64, colour = "#8B1E3F") {
  if (!base64) return "";
  return new Promise((resolve) => {
    const image = new Image();
    image.onload = () => {
      const canvas = document.createElement("canvas");
      canvas.width = image.width;
      canvas.height = image.height;
      const ctx = canvas.getContext("2d");
      ctx.drawImage(image, 0, 0);
      ctx.globalCompositeOperation = "source-in";
      ctx.fillStyle = colour;
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      resolve(canvas.toDataURL("image/png"));
    };
    image.onerror = () => resolve("");
    image.src = "data:image/png;base64," + base64;
  });
}
