import { IconButton, Tooltip } from "@mui/material";
import VolumeUpIcon from "@mui/icons-material/VolumeUp";
import StopIcon from "@mui/icons-material/Stop";

export default function VoiceReply({ text, disabled }) {
  if (!text || !window.speechSynthesis || !window.SpeechSynthesisUtterance) return null;

  function speak() {
    window.speechSynthesis.cancel();
    const reply = new SpeechSynthesisUtterance(text);
    reply.lang = /[\u0900-\u097f]/.test(text) ? "hi-IN" : "en-IN";
    reply.rate = 0.95;
    window.speechSynthesis.speak(reply);
  }

  return (
    <span>
      <Tooltip title="Read reply aloud">
        <span><IconButton disabled={disabled} size="small" aria-label="Read reply aloud" onClick={speak}>
          <VolumeUpIcon fontSize="small" />
        </IconButton></span>
      </Tooltip>
      <Tooltip title="Stop speaking">
        <IconButton size="small" aria-label="Stop speaking" onClick={() => window.speechSynthesis.cancel()}>
          <StopIcon fontSize="small" />
        </IconButton>
      </Tooltip>
    </span>
  );
}
