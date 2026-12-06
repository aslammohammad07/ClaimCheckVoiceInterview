import { useCallback, useEffect, useRef, useState } from "react";

const MAX_SECONDS = 180; // auto-stop so recordings stay small
const MIME_CANDIDATES = [
  "audio/webm;codecs=opus",
  "audio/webm",
  "audio/mp4",
  "audio/ogg;codecs=opus",
];

function pickMime() {
  if (typeof MediaRecorder === "undefined") return "";
  return MIME_CANDIDATES.find((t) => MediaRecorder.isTypeSupported(t)) || "";
}

export function fileNameFor(mime) {
  if (mime.includes("mp4")) return "answer.mp4";
  if (mime.includes("ogg")) return "answer.ogg";
  return "answer.webm";
}

function friendlyError(err) {
  switch (err && err.name) {
    case "NotAllowedError":
    case "SecurityError":
      return "Microphone access is blocked. Click the lock icon in the address bar, allow the microphone, and try again.";
    case "NotFoundError":
    case "OverconstrainedError":
      return "No microphone was found. Plug one in or check your system sound settings.";
    case "NotReadableError":
      return "The microphone is being used by another app. Close it and try again.";
    default:
      return "Could not start recording: " + ((err && err.message) || "unknown error");
  }
}

/**
 * state: "idle" | "recording"
 * start()  -> begins recording (throws a readable Error if it cannot)
 * stop()   -> resolves with { blob, mime, seconds }
 * cancel() -> stops and throws the recording away
 */
export default function useRecorder() {
  const supported =
    typeof navigator !== "undefined" &&
    !!navigator.mediaDevices?.getUserMedia &&
    typeof MediaRecorder !== "undefined";

  const [state, setState] = useState("idle");
  const [seconds, setSeconds] = useState(0);

  const recRef = useRef(null);
  const streamRef = useRef(null);
  const chunksRef = useRef([]);
  const timerRef = useRef(null);
  const startedRef = useRef(0);
  const resolveRef = useRef(null);
  const discardRef = useRef(false);

  const cleanup = useCallback(() => {
    clearInterval(timerRef.current);
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    recRef.current = null;
    setState("idle");
  }, []);

  const stop = useCallback(
    () =>
      new Promise((resolve) => {
        const rec = recRef.current;
        if (!rec || rec.state === "inactive") return resolve(null);
        resolveRef.current = resolve;
        rec.stop(); // onstop below builds the blob
      }),
    []
  );

  const start = useCallback(async () => {
    if (!supported) {
      throw new Error(
        "Recording is not supported in this browser. Use Chrome, Edge or Firefox on http://localhost."
      );
    }
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true },
      });
    } catch (err) {
      throw new Error(friendlyError(err));
    }

    const mime = pickMime();
    let rec;
    try {
      rec = mime ? new MediaRecorder(stream, { mimeType: mime }) : new MediaRecorder(stream);
    } catch (err) {
      stream.getTracks().forEach((t) => t.stop());
      throw new Error(friendlyError(err));
    }

    chunksRef.current = [];
    discardRef.current = false;
    rec.ondataavailable = (e) => {
      if (e.data && e.data.size > 0) chunksRef.current.push(e.data);
    };
    rec.onstop = () => {
      const type = rec.mimeType || mime || "audio/webm";
      const blob = new Blob(chunksRef.current, { type });
      const secs = (Date.now() - startedRef.current) / 1000;
      const resolve = resolveRef.current;
      resolveRef.current = null;
      cleanup();
      if (resolve) resolve(discardRef.current ? null : { blob, mime: type, seconds: secs });
    };

    streamRef.current = stream;
    recRef.current = rec;
    startedRef.current = Date.now();
    setSeconds(0);
    rec.start(250);
    setState("recording");
    timerRef.current = setInterval(() => {
      const s = Math.floor((Date.now() - startedRef.current) / 1000);
      setSeconds(s);
      if (s >= MAX_SECONDS) rec.state !== "inactive" && rec.stop();
    }, 250);
  }, [supported, cleanup]);

  const cancel = useCallback(() => {
    discardRef.current = true;
    const rec = recRef.current;
    if (rec && rec.state !== "inactive") rec.stop();
    else cleanup();
  }, [cleanup]);

  // release the microphone if the page is left mid-recording
  useEffect(() => () => {
    discardRef.current = true;
    if (recRef.current && recRef.current.state !== "inactive") recRef.current.stop();
    clearInterval(timerRef.current);
    streamRef.current?.getTracks().forEach((t) => t.stop());
  }, []);

  return { supported, state, seconds, start, stop, cancel, maxSeconds: MAX_SECONDS };
}
