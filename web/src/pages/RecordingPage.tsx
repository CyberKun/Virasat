import { FamilyBook } from "../components/FamilyBook";
import observations from "../../../evaluation/pasta-75.json";
import { RECORDING_NOTES_KEY, useRecordingUrl, RECORDING_START_STEP, RecordingCredit, recording } from "../lib/recording";

/** /recording: the real pasta excerpt, opened at the matched step (68.43 s). */
export function RecordingPage() {
  const clipUrl = useRecordingUrl();
  const evidence = recording.steps.find(s => s.id === RECORDING_START_STEP)?.evidence;
  const spoken = evidence?.find(e => e.source === "speech");
  const seen = evidence?.find(e => e.source === "visual");
  return (
    <FamilyBook
      source="recording"
      recipe={recording}
      videoUrl={clipUrl}
      initialStepId={RECORDING_START_STEP}
      notesKey={RECORDING_NOTES_KEY}
      subtitle="Homemade pasta · real recording"
      recordingCredit={<>
        <RecordingCredit />
        {spoken && seen && <details className="recording-trace">
          <summary>How AWS Strands checked this action</summary>
          <p>Saved local run · {observations.frames.length} candidate frames · 1 sent to the model</p>
          <p>Whisper transcribed “{spoken.text}” at {spoken.at.toFixed(2)}s.
            The Strands Agents SDK sent the {seen.at.toFixed(2)}s frame to Qwen3-VL 2B
            through Ollama on this computer. The model reported “{seen.text}”.</p>
          <p>Virasat matched the two actions. The frame alone cannot tell you when to stop.</p>
        </details>}
      </>}
    />
  );
}
