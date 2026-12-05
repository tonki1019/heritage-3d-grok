const fileInput = document.getElementById("file");
const filename = document.getElementById("filename");
const convertBtn = document.getElementById("convert");
const statusEl = document.getElementById("status");
const result = document.getElementById("result");
const analysis = document.getElementById("analysis");
const metrics = document.getElementById("metrics");
const dlConverted = document.getElementById("dl-converted");
const dlOriginal = document.getElementById("dl-original");
const convertForm = document.getElementById("convert-form");

let convertedUrl = "";
let originalUrl = "";
let jobId = "";
const chatLog = document.getElementById("chat-log");
const chatForm = document.getElementById("chat-form");
const chatInput = document.getElementById("chat-input");
const chatSend = document.getElementById("chat-send");
const mwUpload = document.getElementById("mw-upload");
const mwResult = document.getElementById("mw-result");

function renderChat(history) {
  if (!chatLog) {
    return;
  }
  chatLog.innerHTML = "";
  for (const item of history || []) {
    const bubble = document.createElement("div");
    bubble.className = "bubble " + (item.role === "user" ? "user" : "assistant");
    bubble.textContent = item.text || "";
    chatLog.appendChild(bubble);
  }
  chatLog.scrollTop = chatLog.scrollHeight;
}

if (convertForm) {
  convertForm.addEventListener("submit", (event) => {
    event.preventDefault();
  });
}

fileInput.addEventListener("change", () => {
  filename.textContent = fileInput.files[0] ? fileInput.files[0].name : "선택된 파일 없음";
});

async function saveJobFile(url, fallbackName) {
  if (!url) {
    throw new Error("아직 변환 결과가 없습니다.");
  }
  const sep = url.includes("?") ? "&" : "?";
  const resp = await fetch(`${url}${sep}save=1`);
  if (!resp.ok) {
    throw new Error("파일을 가져오지 못했습니다.");
  }
  const blob = await resp.blob();
  const header = resp.headers.get("Content-Disposition") || "";
  const match = /filename\*?=(?:UTF-8''|")?([^\";]+)/i.exec(header);
  const name = match ? decodeURIComponent(match[1].replace(/"/g, "")) : fallbackName;
  const objectUrl = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = objectUrl;
  link.download = name;
  link.rel = "noopener";
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(objectUrl);
}

dlConverted.addEventListener("click", async () => {
  try {
    await saveJobFile(convertedUrl, "practical_tool.3mf");
  } catch (err) {
    setStatus(err.message || String(err), true);
  }
});

dlOriginal.addEventListener("click", async () => {
  try {
    await saveJobFile(originalUrl, "original_preserved");
  } catch (err) {
    setStatus(err.message || String(err), true);
  }
});

const progressBox = document.getElementById("progress");
const progressBar = document.getElementById("progress-bar");
const progressLabel = document.getElementById("progress-label");

function setStatus(text, isError) {
  statusEl.hidden = !text;
  statusEl.textContent = text;
  statusEl.classList.toggle("error", Boolean(isError));
}

function showProgress(percent, message) {
  if (!progressBox) {
    return;
  }
  progressBox.hidden = false;
  const value = Math.max(0, Math.min(100, Number(percent) || 0));
  if (progressBar) {
    progressBar.style.width = value + "%";
  }
  if (progressLabel) {
    progressLabel.textContent = value + "% — " + (message || "");
  }
}

function hideProgress() {
  if (progressBox) {
    progressBox.hidden = true;
  }
}

async function pollJobStatus(id) {
  let failures = 0;
  for (;;) {
    const resp = await fetch(`/api/jobs/${id}/status`);
    let data;
    try {
      data = await readConvertJson(resp);
    } catch (err) {
      failures += 1;
      if (failures > 20) {
        throw err;
      }
      await new Promise((resolve) => setTimeout(resolve, 400));
      continue;
    }
    if (!resp.ok && resp.status !== 500) {
      throw new Error(data.error || "진행 상태를 읽지 못했습니다.");
    }
    if (!resp.ok) {
      failures += 1;
      if (failures > 20) {
        throw new Error(data.error || "진행 상태를 읽지 못했습니다.");
      }
      await new Promise((resolve) => setTimeout(resolve, 400));
      continue;
    }
    failures = 0;
    showProgress(data.percent || 0, data.message || "");
    if (data.error && data.done) {
      throw new Error(data.error);
    }
    if (data.done && data.result) {
      return data.result;
    }
    await new Promise((resolve) => setTimeout(resolve, 400));
  }
}

function applyConvertResult(data) {
  let text = (data.analysis_text || "").trim();
  if (data.grok_status !== "ok") {
    text =
      (text ? text + "\n\n" : "") +
      "Grok API 키(XAI_API_KEY)가 없어 실시간 판독을 생략했습니다. " +
      "원본 보존 복사와 소켓형 실용 스탠드 도면은 생성되었습니다.";
  }
  analysis.textContent = text;
  const insp = data.inspection || {};
  metrics.innerHTML = "";
  const rows = [
    ["원본 SHA-256", data.original_sha256],
    ["추정 유형", insp.kind_guess],
    ["면·꼭짓점", `${insp.faces} / ${insp.verts}`],
    ["크기(mm)", (insp.extents_mm || []).join(" × ")],
  ];
  for (const [k, v] of rows) {
    const dt = document.createElement("dt");
    dt.textContent = k;
    const dd = document.createElement("dd");
    dd.textContent = v || "—";
    metrics.append(dt, dd);
  }
  convertedUrl = data.converted_download;
  originalUrl = data.original_download;
  jobId = data.job_id || jobId;
  renderChat(data.history || []);
  result.hidden = false;
}

async function readConvertJson(resp) {
  const raw = await resp.text();
  const trimmed = raw.trim();
  if (!trimmed || trimmed.startsWith("<") || trimmed.toLowerCase().startsWith("<!doctype")) {
    throw new Error(
      "변환 서버가 JSON 대신 웹페이지를 돌려줬습니다. 주소창이 http://127.0.0.1:18787 인지 확인한 뒤 다시 열어 주세요."
    );
  }
  try {
    return JSON.parse(trimmed);
  } catch {
    throw new Error("서버 응답을 읽지 못했습니다. 사이트를 서버로 다시 실행해 주세요.");
  }
}

if (chatForm) {
  chatForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const message = (chatInput.value || "").trim();
    if (!message) {
      setStatus("수정할 내용을 적어 주세요.", true);
      return;
    }
    if (!jobId) {
      setStatus("먼저 도면을 변환하세요.", true);
      return;
    }
    chatSend.disabled = true;
    showProgress(4, "수정 요청을 보내는 중");
    setStatus("요청대로 스탠드만 고치는 중입니다…");
    try {
      const resp = await fetch(`/api/jobs/${jobId}/revise/start`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message }),
      });
      const started = await readConvertJson(resp);
      if (!resp.ok) {
        throw new Error(started.error || "수정 실패");
      }
      const data = await pollJobStatus(jobId);
      chatInput.value = "";
      renderChat(data.history || []);
      convertedUrl = data.converted_download || convertedUrl;
      originalUrl = data.original_download || originalUrl;
      hideProgress();
      setStatus(
        data.refused
          ? "원본은 수정하지 않았습니다. 스탠드 쪽 요청만 가능합니다."
          : "스탠드를 고쳤습니다. 원본 유물 메시지는 그대로입니다."
      );
    } catch (err) {
      hideProgress();
      setStatus(err.message || String(err), true);
    } finally {
      chatSend.disabled = false;
    }
  });
}

if (mwUpload) {
  mwUpload.addEventListener("click", async () => {
    if (!jobId) {
      setStatus("먼저 도면을 변환하세요.", true);
      return;
    }
    const title = (document.getElementById("mw-title").value || "").trim();
    const description = (document.getElementById("mw-description").value || "").trim();
    const uploadType = document.getElementById("mw-type").value;
    const token = (document.getElementById("mw-token").value || "").trim();
    const photoInput = document.getElementById("mw-photos");
    if (!title || !description) {
      setStatus("MakerWorld 제목과 설명을 적어 주세요.", true);
      return;
    }
    mwUpload.disabled = true;
    setStatus("로그인된 크롬 탭으로 MakerWorld 업로드를 시도합니다…");
    try {
      const body = new FormData();
      body.append("title", title);
      body.append("description", description);
      body.append("upload_type", uploadType);
      body.append("token", token);
      body.append("use_chrome", "1");
      if (photoInput && photoInput.files) {
        for (const file of photoInput.files) {
          body.append("photos", file);
        }
      }
      const resp = await fetch(`/api/jobs/${jobId}/makerworld`, {
        method: "POST",
        body,
      });
      const data = await readConvertJson(resp);
      if (!resp.ok) {
        throw new Error(data.error || "MakerWorld 업로드 실패");
      }
      if (mwResult) {
        mwResult.hidden = false;
        mwResult.textContent = JSON.stringify(data, null, 2);
      }
      if (data.ok) {
        setStatus("MakerWorld에 초안이 만들어졌습니다: " + (data.listing_url || data.design_id));
      } else {
        setStatus(
          "MakerWorld 업로드는 성공으로 처리하지 않았습니다. 상태: " + (data.status || "실패"),
          true
        );
      }
    } catch (err) {
      setStatus(err.message || String(err), true);
    } finally {
      mwUpload.disabled = false;
    }
  });
}

convertBtn.addEventListener("click", async () => {
  if (!fileInput.files[0]) {
    setStatus("먼저 도면 파일을 선택하세요.", true);
    return;
  }
  const body = new FormData();
  body.append("file", fileInput.files[0]);
  convertBtn.disabled = true;
  result.hidden = true;
  showProgress(1, "파일을 올리는 중");
  setStatus("변환 진행 중입니다. 큰 파일은 복사·메시 읽기에서 더 걸립니다.");
  try {
    const resp = await fetch("/api/convert/start", { method: "POST", body });
    const started = await readConvertJson(resp);
    if (!resp.ok) {
      throw new Error(started.error || "변환 실패");
    }
    jobId = started.job_id || "";
    const data = await pollJobStatus(jobId);
    applyConvertResult(data);
    hideProgress();
    setStatus("변환이 끝났습니다. 아래 대화에서 스탠드를 더 고칠 수 있습니다.");
  } catch (err) {
    hideProgress();
    setStatus(err.message || String(err), true);
  } finally {
    convertBtn.disabled = false;
  }
});
