/**
 * Shows the actual video frame at a cited timestamp, decoded in the browser
 * from the same file the player uses. Nothing is generated or uploaded.
 */
import { useEffect, useState } from "react";
import { formatTime } from "../lib/media";

const cache = new Map<string, string>();

export function useVideoFrame(src: string | undefined, at: number, width = 360): string | null {
  const key = src ? `${src}@${at}` : "";
  const [url, setUrl] = useState<string | null>(() => cache.get(key) ?? null);

  useEffect(() => {
    setUrl(cache.get(key) ?? null);
    if (!src || cache.has(key)) return;
    let live = true;
    const v = document.createElement("video");
    v.muted = true;
    v.preload = "auto";
    v.playsInline = true;
    const onMeta = () => {
      v.currentTime = Number.isFinite(v.duration) ? Math.min(at, v.duration) : at;
    };
    const onSeeked = () => {
      if (!live || !v.videoWidth) return;
      const canvas = document.createElement("canvas");
      canvas.width = width;
      canvas.height = Math.round((width * v.videoHeight) / v.videoWidth);
      const ctx = canvas.getContext("2d");
      if (!ctx) return;
      try {
        ctx.drawImage(v, 0, 0, canvas.width, canvas.height);
        const data = canvas.toDataURL("image/jpeg", 0.82);
        cache.set(key, data);
        setUrl(data);
      } catch {
        // Decoding can fail on some codecs; the text evidence still stands.
      }
    };
    v.addEventListener("loadedmetadata", onMeta, { once: true });
    v.addEventListener("seeked", onSeeked, { once: true });
    v.src = src;
    return () => {
      live = false;
      v.removeAttribute("src");
      v.load();
    };
  }, [src, at, key, width]);

  return url;
}

interface Props {
  src: string;
  at: number;
  /** What the frame is cited for; used as the image's alternative text. */
  label: string;
}

export function FrameThumb({ src, at, label }: Props) {
  const url = useVideoFrame(src, at);
  return (
    <figure className="frame">
      {url ? (
        <img src={url} alt={`Video frame at ${formatTime(at)}: ${label}`} />
      ) : (
        <span className="frame__empty" aria-hidden="true" />
      )}
      <figcaption>Frame · {formatTime(at)}</figcaption>
    </figure>
  );
}
