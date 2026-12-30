async function api(path, options) {
  const clean = String(path || "").replace(/^\/+/, "").replace(/^api\/+/, "");
  const r = await fetch("/api/" + clean, options);
  if (!r.ok) {
    let data = await r.json().catch(() => ({}));
    throw new Error(
      typeof data.detail === "string"
        ? data.detail
        : "Could not complete this request. Check your input and try again.",
    );
  }
  return r.json();
}

const post = (body, method = "POST") => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export { api, post };
