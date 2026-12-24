import api from "./api";

export async function streamSSE(path, { token, body, signal, onEvent }) {
  const response = await fetch(api.getUri({ url: path }), {
    method: body ? "POST" : "GET",
    headers: {
      Authorization: 'Bearer ' + token,
      Accept: "text/event-stream",
      ...(body && { "Content-Type": "application/json" }),
    },
    body: body && JSON.stringify(body),
    signal,
  });
  if (!response.ok || !response.body) {
    const error = new Error("Stream unavailable (" + response.status + ")");
    error.status = response.status;
    throw error;
  }

  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += value;
      let boundary;
      while ((boundary = /\r?\n\r?\n/.exec(buffer))) {
        const lines = buffer.slice(0, boundary.index).split(/\r?\n/);
        buffer = buffer.slice(boundary.index + boundary[0].length);
        const event = lines.find(line => line.startsWith("event:"))?.slice(6).trim();
        const data = lines.filter(line => line.startsWith("data:"))
          .map(line => line.slice(5)).join("\n");
        if (!data || signal.aborted) continue;
        const payload = JSON.parse(data);
        if (event === "error") {
          const error = new Error(payload.message);
          error.status = payload.status;
          throw error;
        }
        await onEvent(event, payload);
        if (event === "done" || (event === "status" &&
            ["DELIVERED", "CANCELLED"].includes(payload.status))) return;
      }
    }
    if (!signal.aborted) throw new Error("Stream interrupted");
  } finally {
    await reader.cancel().catch(() => {});
  }
}
