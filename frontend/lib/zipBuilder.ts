/**
 * Lightweight zero-dependency standard ZIP (STORE / method 0) builder for browser uploads.
 * Used to package local selected folders or pasted source snippets for /api/repos/upload-zip.
 */

const CRC_TABLE = (() => {
  const table = new Uint32Array(256);
  for (let i = 0; i < 256; i++) {
    let c = i;
    for (let k = 0; k < 8; k++) {
      c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    }
    table[i] = c >>> 0;
  }
  return table;
})();

function crc32(bytes: Uint8Array): number {
  let c = 0xffffffff;
  for (let i = 0; i < bytes.length; i++) {
    c = CRC_TABLE[(c ^ bytes[i]) & 0xff] ^ (c >>> 8);
  }
  return (c ^ 0xffffffff) >>> 0;
}

const SKIP_DIRS = new Set([
  "node_modules", ".git", "dist", "build", ".next", "__pycache__",
  "venv", ".venv", ".idea", ".vscode", "target", "vendor", "coverage",
  ".turbo", ".cache", "out", "tmp", ".pytest_cache", ".mypy_cache", "__macosx",
]);

const SKIP_EXTS = [
  ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".svg", ".mp4", ".mp3", ".mov", ".avi",
  ".woff", ".woff2", ".ttf", ".eot", ".pdf", ".zip", ".tar", ".gz", ".7z", ".rar",
  ".exe", ".dll", ".so", ".dylib", ".pyc", ".pyo", ".class", ".jar", ".war", ".lock",
  ".pem", ".key", ".p12", ".pfx", ".sqlite", ".db", ".map", ".min.js", ".min.css", ".bin", ".dat",
];

const SENSITIVE_FILES = new Set([
  ".env", ".env.local", ".env.production", ".env.development", "credentials.json", "secrets.json", "id_rsa", "id_ed25519",
]);

const SAFE_ENV_TEMPLATES = new Set([".env.example", ".env.sample", ".env.template"]);

export function shouldIncludeLocalFile(relPath: string, size: number): boolean {
  if (!relPath || size <= 0 || size > 512_000) return false;
  const clean = relPath.replace(/\\/g, "/").replace(/^\/+/, "");
  const parts = clean.split("/").filter(Boolean);
  if (!parts.length) return false;
  if (parts.some((p) => SKIP_DIRS.has(p.toLowerCase()))) return false;
  const base = parts[parts.length - 1].toLowerCase();
  if (SENSITIVE_FILES.has(base) || (base.startsWith(".env.") && !SAFE_ENV_TEMPLATES.has(base))) return false;
  const low = clean.toLowerCase();
  if (SKIP_EXTS.some((ext) => low.endsWith(ext))) return false;
  return true;
}

export interface ZipEntryInput {
  path: string;
  data: Uint8Array;
}

export function buildZipBlob(entries: ZipEntryInput[]): Blob {
  const encoder = new TextEncoder();
  const localParts: Uint8Array[] = [];
  const centralParts: Uint8Array[] = [];
  const seenPaths = new Set<string>();
  let offset = 0;
  let count = 0;

  for (const entry of entries) {
    const cleanPath = entry.path.replace(/\\/g, "/").replace(/^\/+/, "").replace(/\/+/g, "/");
    if (!cleanPath) continue;
    const dedupKey = cleanPath.toLowerCase();
    if (seenPaths.has(dedupKey)) continue;
    seenPaths.add(dedupKey);

    const nameBytes = encoder.encode(cleanPath);
    const data = entry.data;
    const crc = crc32(data);
    const size = data.length;

    // Local file header (30 bytes + filename)
    const lh = new Uint8Array(30 + nameBytes.length);
    const lv = new DataView(lh.buffer);
    lv.setUint32(0, 0x04034b50, true);
    lv.setUint16(4, 20, true); // version needed
    lv.setUint16(6, 0x0800, true); // UTF-8 flag
    lv.setUint16(8, 0, true); // STORE
    lv.setUint16(10, 0, true);
    lv.setUint16(12, 0, true);
    lv.setUint32(14, crc, true);
    lv.setUint32(18, size, true);
    lv.setUint32(22, size, true);
    lv.setUint16(26, nameBytes.length, true);
    lv.setUint16(28, 0, true);
    lh.set(nameBytes, 30);

    localParts.push(lh, data);

    // Central directory header (46 bytes + filename)
    const ch = new Uint8Array(46 + nameBytes.length);
    const cv = new DataView(ch.buffer);
    cv.setUint32(0, 0x02014b50, true);
    cv.setUint16(4, 20, true);
    cv.setUint16(6, 20, true);
    cv.setUint16(8, 0x0800, true);
    cv.setUint16(10, 0, true);
    cv.setUint16(12, 0, true);
    cv.setUint16(14, 0, true);
    cv.setUint32(16, crc, true);
    cv.setUint32(20, size, true);
    cv.setUint32(24, size, true);
    cv.setUint16(28, nameBytes.length, true);
    cv.setUint16(30, 0, true);
    cv.setUint16(32, 0, true);
    cv.setUint16(34, 0, true);
    cv.setUint16(36, 0, true);
    cv.setUint32(38, 0, true);
    cv.setUint32(42, offset, true);
    ch.set(nameBytes, 46);
    centralParts.push(ch);

    offset += lh.length + data.length;
    count += 1;
  }

  let centralSize = 0;
  for (const c of centralParts) centralSize += c.length;

  // End of central directory record (22 bytes)
  const eocd = new Uint8Array(22);
  const ev = new DataView(eocd.buffer);
  ev.setUint32(0, 0x06054b50, true);
  ev.setUint16(4, 0, true);
  ev.setUint16(6, 0, true);
  ev.setUint16(8, count, true);
  ev.setUint16(10, count, true);
  ev.setUint32(12, centralSize, true);
  ev.setUint32(16, offset, true);
  ev.setUint16(20, 0, true);

  const chunks: BlobPart[] = [
    ...localParts.map((u) => new Uint8Array(u)),
    ...centralParts.map((u) => new Uint8Array(u)),
    new Uint8Array(eocd),
  ];
  return new Blob(chunks, { type: "application/zip" });
}
