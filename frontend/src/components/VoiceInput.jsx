import { useEffect, useRef, useState } from "react";
import { CircularProgress, IconButton, Tooltip } from "@mui/material";
import MicIcon from "@mui/icons-material/Mic";
import StopIcon from "@mui/icons-material/Stop";
import api from "../api";

const formats = ["audio/webm", "audio/mp4", "audio/ogg"];

function release(job) {
  clearTimeout(job.timer);
  job.stream?.getTracks().forEach(track => track.stop());
}

export default function VoiceInput({ disabled, onTranscript, onBusy, onNotice }) {
  const active = useRef(null);
  const [phase, setPhase] = useState("idle");
  const recording = phase === "recording";
  const waiting = phase === "permission" || phase === "upload";

  useEffect(() => () => {
    const job = active.current;
    if (!job) return;
    active.current = null;
    job.abort.abort();
    if (job.recorder?.state === "recording") job.recorder.stop();
    release(job);
  }, []);

  function finish(job, notice) {
    release(job);
    if (active.current !== job) return;
    active.current = null;
    setPhase("idle");
    onBusy(false);
    onNotice(notice);
  }

  async function transcribe(job, mime) {
    release(job);
    if (active.current !== job) return;
    setPhase("upload");
    onNotice("Transcribing with Groq…");
    const audio = new Blob(job.chunks, { type: mime });
    if (!audio.size || audio.size > 5 * 1024 * 1024) {
      finish(job, "Try a shorter, audible recording (maximum 5 MiB).");
      return;
    }
    const body = new FormData();
    body.append("file", audio, "recording." + (mime === "audio/mp4" ? "m4a" : mime.split("/")[1]));
    try {
      const { data } = await api.post("/api/voice/transcribe", body, {
        signal: job.abort.signal, timeout: 55000,
      });
      if (active.current !== job) return;
      onTranscript(data.text);
      finish(job, "Review the transcript, especially quantities and allergies, before sending.");
    } catch (err) {
      const detail = err.response?.data?.detail;
      finish(job, typeof detail === "string" ? detail : "Transcription failed. Try again or type your request.");
    }
  }

  async function start() {
    if (active.current || disabled) return;
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
      onNotice("Recording requires a supported browser on HTTPS or localhost.");
      return;
    }
    const mime = formats.find(type => MediaRecorder.isTypeSupported(type));
    if (!mime) return onNotice("This browser has no supported audio format.");
    const job = { chunks: [], abort: new AbortController() };
    active.current = job;
    window.speechSynthesis?.cancel();
    onBusy(true);
    onNotice("Allow microphone access to start recording.");
    setPhase("permission");
    try {
      job.stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (active.current !== job) return release(job);
      const recorder = new MediaRecorder(job.stream, { mimeType: mime });
      job.recorder = recorder;
      recorder.ondataavailable = event => job.chunks.push(event.data);
      recorder.onerror = () => finish(job, "Recording failed. Please try again.");
      recorder.onstop = () => transcribe(job, mime);
      recorder.start();
      setPhase("recording");
      onNotice("Recording… Stop to transcribe. Recording ends after 30 seconds.");
      job.timer = setTimeout(() => {
        if (recorder.state === "recording") recorder.stop();
      }, 30000);
    } catch {
      finish(job, "Microphone unavailable. Check browser permissions or type your message.");
    }
  }

  const label = recording ? "Stop recording and transcribe" : "Record a message with Groq Whisper";
  return (
    <Tooltip title={label}>
      <span>
        <IconButton type="button" aria-label={label} color={recording ? "error" : "primary"}
          disabled={waiting || (disabled && !recording)}
          onClick={recording ? () => active.current?.recorder.stop() : start}>
          {waiting ? <CircularProgress size={21} /> : recording ? <StopIcon /> : <MicIcon />}
        </IconButton>
      </span>
    </Tooltip>
  );
}
