import { build } from "esbuild";
import { mkdir, copyFile } from "node:fs/promises";
await mkdir("build", { recursive: true });
await build({
  entryPoints: ["src/main.jsx"],
  bundle: true,
  external: ["/stage/*"],
  minify: true,
  outfile: "build/ui.js",
  jsx: "automatic",
  define: { "process.env.NODE_ENV": '"production"' },
  legalComments: "eof",
});
await copyFile("index.html", "build/index.html");
