import { useCallback, useEffect, useRef, useState } from "react";

// The interviewer's voice, using the browser's built-in text-to-speech.
// Free, no API key, works offline. Quality depends on the voices installed:
// Microsoft Edge ships natural-sounding "Online (Natural)" voices; Chrome on
// Windows has fewer. The voice picker lets you choose.

const KEY_ON = "claimcheck_voice_on";
const KEY_VOICE = "claimcheck_voice_uri";

// Browser storage can be blocked, so every access is wrapped.
const read = (k) => {
  try { return localStorage.getItem(k); } catch { return null; }
};
const write = (k, v) => {
  try { localStorage.setItem(k, v); } catch { /* ignore */ }
};

function englishFirst(list) {
  const en = list.filter((v) => /^en/i.test(v.lang));
  return en.length ? en : list;
}

function pickDefault(list) {
  const en = englishFirst(list);
  return (
    en.find((v) => /natural/i.test(v.name) && /^en-(IN|GB|US)/i.test(v.lang)) ||
    en.find((v) => /natural/i.test(v.name)) ||
    en.find((v) => /^en-IN/i.test(v.lang)) ||
    en.find((v) => /^en-US/i.test(v.lang)) ||
    en[0] ||
    null
  );
}

export default function useSpeech() {
  const supported =
    typeof window !== "undefined" &&
    "speechSynthesis" in window &&
    typeof SpeechSynthesisUtterance !== "undefined";

  const [voices, setVoices] = useState([]);
  const [enabled, setEnabledState] = useState(() => read(KEY_ON) !== "0");
  const [voiceURI, setVoiceURIState] = useState(() => read(KEY_VOICE) || "");
  const [speaking, setSpeaking] = useState(false);

  // Latest values live in a ref so speak() can stay stable and never read stale settings.
  const live = useRef({ enabled, voiceURI, voices });
  live.current = { enabled, voiceURI, voices };
  const token = useRef(0); // bumps on every speak/stop so a cancelled utterance cannot fire callbacks

  useEffect(() => {
    if (!supported) return undefined;
    const load = () => setVoices(englishFirst(window.speechSynthesis.getVoices()));
    load();
    window.speechSynthesis.addEventListener?.("voiceschanged", load);
    return () => window.speechSynthesis.removeEventListener?.("voiceschanged", load);
  }, [supported]);

  const stop = useCallback(() => {
    token.current += 1;
    if (supported) window.speechSynthesis.cancel();
    setSpeaking(false);
  }, [supported]);

  // Speak `text`, then call onEnd (also called if speech fails, so callers never hang).
  // Returns false if nothing will be spoken (muted or unsupported).
  const speak = useCallback(
    (text, onEnd) => {
      const { enabled: on, voiceURI: uri, voices: list } = live.current;
      if (!supported || !on || !text) return false;
      stop();
      const mine = ++token.current;
      const u = new SpeechSynthesisUtterance(text);
      const voice = list.find((v) => v.voiceURI === uri) || pickDefault(list);
      if (voice) {
        u.voice = voice;
        u.lang = voice.lang;
      } else {
        u.lang = "en-US";
      }
      u.rate = 1;
      u.onstart = () => token.current === mine && setSpeaking(true);
      const finish = () => {
        if (token.current !== mine) return; // cancelled on purpose: stay quiet
        setSpeaking(false);
        onEnd?.();
      };
      u.onend = finish;
      u.onerror = finish;
      // Chrome can drop an utterance queued in the same tick as cancel(); wait a moment.
      setTimeout(() => {
        if (token.current === mine) window.speechSynthesis.speak(u);
      }, 80);
      return true;
    },
    [supported, stop]
  );

  const setEnabled = useCallback(
    (on) => {
      setEnabledState(on);
      write(KEY_ON, on ? "1" : "0");
      if (!on) stop();
    },
    [stop]
  );

  const setVoiceURI = useCallback((uri) => {
    setVoiceURIState(uri);
    write(KEY_VOICE, uri);
  }, []);

  // never keep talking after the page is left
  useEffect(() => () => {
    token.current += 1;
    if (supported) window.speechSynthesis.cancel();
  }, [supported]);

  const effectiveURI = voiceURI || pickDefault(voices)?.voiceURI || "";

  return {
    supported, enabled, setEnabled, voices, voiceURI: effectiveURI,
    setVoiceURI, speaking, speak, stop,
  };
}
