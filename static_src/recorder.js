export function initRecorder() {
  document.querySelectorAll("[data-recorder]").forEach((panel) => {
    const start = panel.querySelector("[data-record-start]");
    const stop = panel.querySelector("[data-record-stop]");
    const status = panel.querySelector("[data-recorder-status]");
    let recorder = null;
    let chunks = [];

    start?.addEventListener("click", async () => {
      if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
        status.textContent = "Browser recording is not supported. Continue with timer-only practice.";
        return;
      }
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        const mimeType = ["audio/webm", "audio/mp4", "audio/ogg"].find((type) =>
          MediaRecorder.isTypeSupported(type)
        );
        recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
        chunks = [];
        recorder.ondataavailable = (event) => {
          if (event.data.size) chunks.push(event.data);
        };
        recorder.onstop = () => {
          stream.getTracks().forEach((track) => track.stop());
          const blob = new Blob(chunks, { type: recorder.mimeType || "application/octet-stream" });
          status.textContent = blob.size
            ? "Recording stopped. Review and upload when connected."
            : "No audio was captured.";
          stop.hidden = true;
          start.hidden = false;
        };
        recorder.start();
        status.textContent = "Recording in progress.";
        start.hidden = true;
        stop.hidden = false;
      } catch (error) {
        status.textContent =
          error?.name === "NotFoundError"
            ? "No microphone found. Connect one or continue with text practice."
            : "Microphone access is blocked. Enable it in browser settings or continue with text practice.";
      }
    });

    stop?.addEventListener("click", () => {
      if (recorder?.state !== "inactive") recorder.stop();
    });

    window.addEventListener("beforeunload", () => {
      if (recorder?.state !== "inactive") recorder.stop();
    });
  });
}
