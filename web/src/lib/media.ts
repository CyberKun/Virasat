import { MAX_CHECK_BYTES, MAX_VIDEO_BYTES, MAX_VIDEO_SECONDS, VIDEO_TYPES } from "./api";

/** 0:18, 1:05 */
export function formatTime(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

/** Checks the browser can know before sending. The server re-checks everything. */
export function checkVideoFile(file: File): string | null {
  if (!(VIDEO_TYPES as readonly string[]).includes(file.type)) {
    return "Please choose an MP4, WebM or MOV video.";
  }
  if (file.size === 0) return "This file is empty.";
  if (file.size > MAX_VIDEO_BYTES) {
    return `This video is ${formatBytes(file.size)}. The limit is 200 MB.`;
  }
  return null;
}

export function checkVideoDuration(seconds: number): string | null {
  if (Number.isFinite(seconds) && seconds > MAX_VIDEO_SECONDS) {
    return `This video is ${formatTime(seconds)} long. Please trim it to 5 minutes or less.`;
  }
  return null;
}

/** Reads the duration from file metadata; resolves NaN if the browser can't tell. */
export function readVideoDuration(url: string): Promise<number> {
  return new Promise((resolve) => {
    const video = document.createElement("video");
    const done = (value: number) => {
      video.removeAttribute("src");
      video.load();
      resolve(value);
    };
    video.preload = "metadata";
    video.muted = true;
    video.onloadedmetadata = () => done(video.duration);
    video.onerror = () => done(Number.NaN);
    video.src = url;
  });
}

function canvasToBlob(canvas: HTMLCanvasElement, quality: number): Promise<Blob> {
  return new Promise((resolve, reject) =>
    canvas.toBlob((b) => (b ? resolve(b) : reject(new Error("encode"))), "image/jpeg", quality),
  );
}

async function blobToBase64(blob: Blob): Promise<string> {
  const url: string = await new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(blob);
  });
  // Strip the "data:image/jpeg;base64," prefix; the API wants raw base64.
  return url.slice(url.indexOf(",") + 1);
}

/**
 * Converts any browser-readable image into a resized JPEG as raw base64,
 * stepping quality down until it fits the 8 MiB request limit.
 */
export async function photoToJpegBase64(file: File, maxSide = 1280): Promise<string> {
  if (!file.type.startsWith("image/")) throw new Error("Please choose a photo.");
  const url = URL.createObjectURL(file);
  try {
    const img = new Image();
    img.decoding = "async";
    img.src = url;
    await img.decode();
    const scale = Math.min(1, maxSide / Math.max(img.naturalWidth, img.naturalHeight));
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(img.naturalWidth * scale));
    canvas.height = Math.max(1, Math.round(img.naturalHeight * scale));
    const ctx = canvas.getContext("2d");
    if (!ctx) throw new Error("Your browser could not read this photo.");
    ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
    for (const quality of [0.85, 0.7, 0.5]) {
      const b64 = await blobToBase64(await canvasToBlob(canvas, quality));
      // Leave room for the step JSON in the same request.
      if (b64.length < MAX_CHECK_BYTES - 64 * 1024) return b64;
    }
    throw new Error("This photo is too large to check.");
  } catch (err) {
    if (err instanceof Error && err.message.startsWith("This photo")) throw err;
    throw new Error("Your browser could not read this photo. Try another one.");
  } finally {
    URL.revokeObjectURL(url);
  }
}
