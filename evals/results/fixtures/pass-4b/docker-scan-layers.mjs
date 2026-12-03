// Scan the fixture's saved metadata and uncompressed Docker layer payloads.
import { spawnSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { gunzipSync } from "node:zlib";

const [, , archive, history, ...markers] = process.argv;
const scratch = mkdtempSync(join(tmpdir(), "pass4b-image-"));
const sentinels = markers.map((marker) => Buffer.from(marker));

function scan(bytes, label) {
  if (sentinels.some((marker) => bytes.includes(marker))) {
    throw new Error(`Synthetic marker in ${label}`);
  }
}

try {
  const unpack = spawnSync("tar", ["-xf", archive, "-C", scratch], { stdio: "inherit" });
  if (unpack.status !== 0) throw new Error("Cannot unpack saved Docker image");
  scan(readFileSync(history), "image history");
  const manifest = JSON.parse(readFileSync(join(scratch, "manifest.json"), "utf8"));
  for (const image of manifest) {
    scan(readFileSync(join(scratch, image.Config)), "image config");
    for (const layer of image.Layers) {
      const stored = readFileSync(join(scratch, layer));
      const bytes = stored[0] === 0x1f && stored[1] === 0x8b ? gunzipSync(stored) : stored;
      if (bytes[0] === 0x28 && bytes[1] === 0xb5 && bytes[2] === 0x2f && bytes[3] === 0xfd) {
        throw new Error("Unexpected zstd-compressed image layer");
      }
      scan(bytes, "image layer");
    }
  }
  console.log(`PASS Docker history, config and ${manifest[0].Layers.length} image layers`);
} finally {
  rmSync(scratch, { recursive: true, force: true });
}
