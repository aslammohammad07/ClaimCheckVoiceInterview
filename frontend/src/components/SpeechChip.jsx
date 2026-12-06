// Small summary line for one spoken answer: pace and pauses.
export default function SpeechChip({ speech, light = false }) {
  if (!speech) return null;
  const parts = ["Spoken"];
  if (speech.wpm) parts.push(`${speech.wpm} wpm`);
  if (speech.long_pauses) {
    parts.push(`${speech.long_pauses} long pause${speech.long_pauses > 1 ? "s" : ""}`);
  }
  if (speech.first_word_delay >= 6) parts.push(`${speech.first_word_delay}s to start`);
  return <span className={"speech-chip" + (light ? " light" : "")}>{parts.join(" · ")}</span>;
}
