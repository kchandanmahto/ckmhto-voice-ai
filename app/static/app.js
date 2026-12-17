"use strict";

const elements = {
  clearHistory: document.querySelector("#clearHistory"),
  conversationSubtitle: document.querySelector("#conversationSubtitle"),
  conversationTitle: document.querySelector("#conversationTitle"),
  historyList: document.querySelector("#historyList"),
  languageSelect: document.querySelector("#languageSelect"),
  messageForm: document.querySelector("#messageForm"),
  messageInput: document.querySelector("#messageInput"),
  messageList: document.querySelector("#messageList"),
  micButton: document.querySelector("#micButton"),
  muteVoice: document.querySelector("#muteVoice"),
  newConversation: document.querySelector("#newConversation"),
  notice: document.querySelector("#notice"),
  sendButton: document.querySelector("#sendButton"),
  serviceNotice: document.querySelector("#serviceNotice"),
  serviceState: document.querySelector("#serviceState"),
  serviceStateText: document.querySelector("#serviceStateText"),
  stopVoice: document.querySelector("#stopVoice"),
  visualizer: document.querySelector("#visualizer"),
  voiceSelect: document.querySelector("#voiceSelect"),
  voiceStage: document.querySelector("#voiceStage"),
  voiceStatus: document.querySelector("#voiceStatus"),
};

const state = {
  conversationId: null,
  messages: [],
  muted: false,
  pendingMessage: null,
  recognition: null,
  recognitionActive: false,
  recognitionRestartTimer: null,
  recognitionRetryDelay: 300,
  recognitionStopPromise: null,
  sending: false,
  speaking: false,
  speechCompletion: null,
  speechUtterance: null,
  voices: [],
  voiceSessionActive: false,
  voiceSessionId: 0,
};

const speechLocales = {
  hinglish: "hi-IN",
  "hi-IN": "hi-IN",
  "en-IN": "en-IN",
  "en-US": "en-US",
};

const languageNames = {
  hinglish: "Hinglish",
  "hi-IN": "Hindi",
  "en-IN": "English (India)",
  "en-US": "English (US)",
};

function setNotice(message, kind = "error") {
  elements.notice.textContent = message;
  elements.notice.dataset.kind = kind;
  elements.notice.hidden = !message;
}

function setActivity(activity, message) {
  elements.voiceStage.dataset.state = activity;
  elements.voiceStatus.textContent = message;
  elements.stopVoice.disabled = !state.voiceSessionActive && !state.speaking;
  elements.micButton.setAttribute("aria-pressed", String(state.voiceSessionActive));
  elements.micButton.setAttribute(
    "aria-label",
    state.voiceSessionActive ? "Stop voice conversation" : "Start voice conversation",
  );
  elements.micButton.title = state.voiceSessionActive ? "Stop voice conversation" : "Start voice conversation";
}

function createVisualizer() {
  const fragment = document.createDocumentFragment();
  for (let index = 0; index < 31; index += 1) {
    const bar = document.createElement("span");
    const height = 8 + ((index * 17 + 11) % 25);
    bar.style.setProperty("--bar-height", `${height}px`);
    bar.style.setProperty("--bar-delay", `${(index % 9) * -85}ms`);
    fragment.append(bar);
  }
  elements.visualizer.replaceChildren(fragment);
}

async function requestJson(path, options = {}) {
  let response;
  try {
    response = await fetch(path, {
      ...options,
      headers: {
        Accept: "application/json",
        ...(options.body ? { "Content-Type": "application/json" } : {}),
        ...options.headers,
      },
    });
  } catch {
    throw new Error("Cannot reach CKMHTO.AI. Check that the app server is running, then try again.");
  }

  let payload = {};
  try {
    payload = await response.json();
  } catch {
    if (!response.ok) {
      throw new Error(`The server returned an unexpected response (${response.status}).`);
    }
  }

  if (!response.ok) {
    throw new Error(payload.detail || `The request failed (${response.status}).`);
  }
  return payload;
}

function formatTime(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return new Intl.DateTimeFormat(undefined, { hour: "numeric", minute: "2-digit" }).format(date);
}

function createMessage(message, pending = false) {
  const article = document.createElement("article");
  const role = message.role === "user" ? "user" : "assistant";
  article.className = `message ${role}${pending ? " pending" : ""}`;

  const speaker = document.createElement("div");
  speaker.className = "message-speaker";
  const languageLabel = languageNames[message.language] || message.language;
  const languageSuffix = languageLabel ? ` · ${languageLabel}` : "";
  speaker.textContent = `${role === "user" ? "You" : "CKMHTO.AI"}${languageSuffix}`;

  const copy = document.createElement("p");
  copy.className = "message-copy";
  copy.textContent = message.content;

  article.append(speaker, copy);
  if (message.created_at) {
    const time = document.createElement("time");
    time.className = "message-time";
    time.dateTime = message.created_at;
    time.textContent = formatTime(message.created_at);
    article.append(time);
  }
  return article;
}

function renderMessages() {
  const fragment = document.createDocumentFragment();
  if (state.messages.length === 0 && !state.pendingMessage) {
    const welcome = document.createElement("div");
    welcome.className = "welcome";
    const mark = document.createElement("p");
    mark.className = "welcome-mark";
    mark.setAttribute("aria-hidden", "true");
    mark.textContent = "CK";
    const heading = document.createElement("h3");
    heading.textContent = "What would you like to talk about?";
    const description = document.createElement("p");
    description.textContent = "Ask naturally, switch languages, or type a message. Your voice settings stay in your browser.";
    welcome.append(mark, heading, description);
    fragment.append(welcome);
  } else {
    state.messages.forEach((message) => fragment.append(createMessage(message)));
    if (state.pendingMessage) {
      fragment.append(createMessage({ role: "user", content: state.pendingMessage }, true));
      const thinking = document.createElement("p");
      thinking.className = "message assistant pending message-copy";
      thinking.setAttribute("role", "status");
      thinking.textContent = "Thinking…";
      fragment.append(thinking);
    }
  }
  elements.messageList.replaceChildren(fragment);
  elements.messageList.scrollTop = elements.messageList.scrollHeight;
}

function renderHistory(conversations) {
  const fragment = document.createDocumentFragment();
  if (conversations.length === 0) {
    const empty = document.createElement("p");
    empty.className = "history-empty";
    empty.textContent = "Your saved conversations will appear here.";
    fragment.append(empty);
  } else {
    conversations.forEach((conversation) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "history-item";
      button.textContent = conversation.title;
      button.title = conversation.title;
      button.dataset.conversationId = conversation.id;
      button.setAttribute("aria-current", String(conversation.id === state.conversationId));
      button.addEventListener("click", () => loadConversation(conversation.id));
      fragment.append(button);
    });
  }
  elements.historyList.replaceChildren(fragment);
}

async function refreshHistory() {
  const result = await requestJson("/api/conversations?limit=50");
  renderHistory(result.conversations);
}

async function checkService() {
  try {
    const health = await requestJson("/api/health");
    elements.serviceState.dataset.state = health.groq_configured ? "ready" : "error";
    elements.serviceStateText.textContent = health.groq_configured ? "AI key set" : "AI setup needed";
    elements.serviceNotice.hidden = false;
    elements.serviceNotice.textContent = health.groq_configured
      ? `Groq model: ${health.model}. Requests may be subject to your account's pricing and rate limits.`
      : "Add GROQ_API_KEY to your local .env file to enable AI replies. Voice transcription and typing remain available.";
  } catch (error) {
    elements.serviceState.dataset.state = "error";
    elements.serviceStateText.textContent = "Server unavailable";
    setNotice(error.message);
  }
}

async function loadConversation(conversationId) {
  if (state.sending) {
    setNotice("Wait for the current response to finish before switching conversations.");
    return;
  }
  setNotice("");
  try {
    const conversation = await requestJson(`/api/conversations/${encodeURIComponent(conversationId)}`);
    state.conversationId = conversation.id;
    state.messages = conversation.messages;
    elements.conversationTitle.textContent = conversation.title;
    elements.conversationSubtitle.textContent = `${conversation.messages.length} messages · saved locally`;
    renderMessages();
    await refreshHistory();
  } catch (error) {
    setNotice(error.message);
  }
}

function beginNewConversation() {
  stopVoice();
  state.conversationId = null;
  state.messages = [];
  state.pendingMessage = null;
  elements.messageInput.value = "";
  elements.conversationTitle.textContent = "Your conversation";
  elements.conversationSubtitle.textContent = "Speak or type in Hindi, English, or Hinglish.";
  setNotice("");
  setActivity("ready", "Ready when you are");
  renderMessages();
  elements.messageInput.focus();
  refreshHistory().catch((error) => setNotice(error.message));
}

function currentLanguage() {
  return elements.languageSelect.value;
}

function selectedSpeechLocale(language = currentLanguage()) {
  return speechLocales[language] || "en-US";
}

function isVoiceSessionCurrent(sessionId) {
  return sessionId !== null
    && state.voiceSessionActive
    && state.voiceSessionId === sessionId;
}

function scheduleRecognitionRestart(delay = 300) {
  if (
    !state.voiceSessionActive
    || state.sending
    || state.speaking
    || state.recognition
    || state.recognitionActive
    || state.recognitionRestartTimer
  ) {
    return;
  }

  const sessionId = state.voiceSessionId;
  setActivity("thinking", "Preparing to listen…");
  state.recognitionRestartTimer = window.setTimeout(async () => {
    state.recognitionRestartTimer = null;
    if (state.recognitionStopPromise) {
      await state.recognitionStopPromise;
    }
    if (isVoiceSessionCurrent(sessionId) && !state.sending && !state.speaking) {
      startRecognition();
    }
  }, delay);
}

async function sendMessage(rawText, voiceSessionId = null) {
  const message = rawText.trim();
  if (!message || state.sending) return;
  const language = currentLanguage();
  const sessionId = voiceSessionId ?? (state.voiceSessionActive ? state.voiceSessionId : null);

  state.sending = true;
  state.pendingMessage = message;
  elements.sendButton.disabled = true;
  elements.micButton.disabled = true;
  elements.newConversation.disabled = true;
  elements.clearHistory.disabled = true;
  setNotice("");
  setActivity("thinking", "Thinking through your message…");
  renderMessages();

  try {
    if (state.recognition) {
      await stopRecognition();
    } else if (state.recognitionStopPromise) {
      await state.recognitionStopPromise;
    }
    const result = await requestJson("/api/chat", {
      method: "POST",
      body: JSON.stringify({
        conversation_id: state.conversationId,
        language,
        message,
      }),
    });
    state.conversationId = result.conversation_id;
    state.messages.push(result.user_message, result.assistant_message);
    state.pendingMessage = null;
    elements.conversationTitle.textContent = result.title;
    elements.conversationSubtitle.textContent = "Saved locally · select another session from history.";
    renderMessages();
    if (sessionId === null) {
      setActivity("ready", "Response ready");
    }
    try {
      await refreshHistory();
    } catch (error) {
      setNotice(`Your reply was saved, but history did not refresh: ${error.message}`, "warning");
    }
    if (sessionId === null || isVoiceSessionCurrent(sessionId)) {
      const speech = speakResponse(result.assistant_message.content, language);
      if (sessionId !== null) {
        await speech;
      }
    }
  } catch (error) {
    state.pendingMessage = null;
    elements.messageInput.value = message;
    renderMessages();
    if (sessionId === null || isVoiceSessionCurrent(sessionId)) {
      setActivity("ready", "Ready when you are");
    }
    setNotice(error.message);
  } finally {
    state.sending = false;
    elements.sendButton.disabled = false;
    elements.micButton.disabled = false;
    elements.newConversation.disabled = false;
    elements.clearHistory.disabled = false;
    elements.messageInput.focus();
    if (isVoiceSessionCurrent(sessionId)) {
      scheduleRecognitionRestart(state.recognitionRetryDelay);
    }
  }
}

function loadVoices() {
  if (!("speechSynthesis" in window)) {
    elements.voiceSelect.replaceChildren(new Option("Speech output unavailable", ""));
    elements.voiceSelect.disabled = true;
    return;
  }

  state.voices = window.speechSynthesis.getVoices();
  const previous = elements.voiceSelect.value;
  const options = [new Option("System default", "")];
  state.voices.forEach((voice) => {
    const option = new Option(`${voice.name} (${voice.lang})`, voice.name);
    options.push(option);
  });
  elements.voiceSelect.replaceChildren(...options);
  if (state.voices.some((voice) => voice.name === previous)) {
    elements.voiceSelect.value = previous;
  }
}

function speakResponse(text, language = currentLanguage()) {
  if (state.muted || !("speechSynthesis" in window) || !("SpeechSynthesisUtterance" in window)) {
    return Promise.resolve();
  }
  if (state.speechUtterance) {
    cancelSpeech();
  }
  const utterance = new SpeechSynthesisUtterance(text);
  const locale = selectedSpeechLocale(language);
  const voice = state.voices.find((candidate) => candidate.name === elements.voiceSelect.value)
    || state.voices.find((candidate) => candidate.lang.toLowerCase() === locale.toLowerCase())
    || state.voices.find((candidate) => candidate.lang.toLowerCase().startsWith(locale.split("-")[0].toLowerCase()));
  utterance.lang = voice?.lang || locale;
  if (voice) utterance.voice = voice;
  return new Promise((resolve) => {
    let completed = false;
    const complete = (error) => {
      if (completed) return;
      completed = true;
      if (state.speechUtterance === utterance) {
        state.speechUtterance = null;
        state.speechCompletion = null;
        state.speaking = false;
        setActivity(
          state.voiceSessionActive ? "thinking" : "ready",
          state.voiceSessionActive ? "Preparing to listen…" : "Response ready",
        );
      }
      if (error && error !== "canceled" && error !== "interrupted") {
        setNotice("Voice playback did not start. You can still read the response or choose another browser voice.");
      }
      resolve();
    };

    state.speechUtterance = utterance;
    state.speechCompletion = complete;
    state.speaking = true;
    setActivity("speaking", "Speaking response…");
    utterance.onstart = () => {
      if (state.speechUtterance === utterance) {
        state.speaking = true;
        setActivity("speaking", "Speaking response…");
      }
    };
    utterance.onend = () => complete();
    utterance.onerror = (event) => complete(event.error);
    try {
      window.speechSynthesis.speak(utterance);
    } catch {
      complete("synthesis-failed");
    }
  });
}

function stopRecognition(abort = false) {
  const recognition = state.recognition;
  if (!recognition) {
    return state.recognitionStopPromise || Promise.resolve();
  }

  state.recognition = null;
  state.recognitionActive = false;
  const previousOnEnd = recognition.onend;
  let resolveStop;
  let completed = false;
  const stopPromise = new Promise((resolve) => {
    resolveStop = resolve;
  });
  const finish = () => {
    if (completed) return;
    completed = true;
    if (state.recognitionStopPromise === stopPromise) {
      state.recognitionStopPromise = null;
    }
    resolveStop();
  };
  state.recognitionStopPromise = stopPromise;
  recognition.onend = (event) => {
    if (typeof previousOnEnd === "function") {
      previousOnEnd(event);
    }
    finish();
  };

  try {
    if (abort) {
      recognition.abort();
    } else {
      recognition.stop();
    }
  } catch {
    try {
      recognition.abort();
    } catch {
      finish();
    }
  }
  return stopPromise;
}

function cancelSpeech() {
  const complete = state.speechCompletion;
  state.speechCompletion = null;
  state.speechUtterance = null;
  state.speaking = false;
  if ("speechSynthesis" in window) {
    window.speechSynthesis.cancel();
  }
  if (complete) complete();
}

function stopVoice() {
  state.voiceSessionActive = false;
  state.voiceSessionId += 1;
  if (state.recognitionRestartTimer) {
    window.clearTimeout(state.recognitionRestartTimer);
    state.recognitionRestartTimer = null;
  }
  stopRecognition(true);
  cancelSpeech();
  state.speaking = false;
  setActivity("ready", "Voice stopped");
}

function recognitionErrorMessage(code) {
  const messages = {
    "audio-capture": "No microphone was found. Connect a microphone or type your message instead.",
    "not-allowed": "Microphone access was denied. Allow it in your browser settings, then try again.",
    "no-speech": "No speech was detected. Try again or type your message.",
    network: "The browser speech service is unavailable. Try again or type your message.",
    "service-not-allowed": "This browser does not allow speech recognition on this page. Try a supported browser or type your message.",
  };
  return messages[code] || `Speech recognition failed (${code}). Try again or type your message.`;
}

function startRecognition() {
  if (
    !state.voiceSessionActive
    || state.sending
    || state.speaking
    || state.recognition
    || state.recognitionActive
  ) {
    return;
  }
  if (state.recognitionStopPromise) {
    scheduleRecognitionRestart(100);
    return;
  }

  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!Recognition) {
    stopVoice();
    setNotice("This browser does not support speech recognition. You can still type a message.");
    return;
  }

  let recognition;
  try {
    recognition = new Recognition();
  } catch {
    stopVoice();
    setNotice("The microphone could not start. Check browser permissions, then try again.");
    return;
  }
  state.recognition = recognition;
  state.recognitionActive = true;
  setActivity("listening", "Requesting microphone access…");
  recognition.lang = selectedSpeechLocale();
  recognition.continuous = true;
  recognition.interimResults = true;
  recognition.maxAlternatives = 1;
  let finalTranscript = "";
  let finalSent = false;

  recognition.onstart = () => {
    if (state.recognition !== recognition) return;
    setNotice("");
    setActivity("listening", "Listening… speak naturally");
  };
  recognition.onresult = (event) => {
    if (state.recognition !== recognition || !state.voiceSessionActive) return;
    const interim = [];
    for (let index = event.resultIndex; index < event.results.length; index += 1) {
      const result = event.results[index];
      if (result.isFinal) {
        finalTranscript += result[0].transcript;
      } else {
        interim.push(result[0].transcript);
      }
    }
    if (interim.length > 0) {
      setActivity("listening", interim.join(" "));
    }
    if (!finalSent && finalTranscript.trim()) {
      finalSent = true;
      state.recognitionRetryDelay = 300;
      const sessionId = state.voiceSessionId;
      stopRecognition();
      sendMessage(finalTranscript, sessionId).catch((error) => setNotice(error.message));
    }
  };
  recognition.onerror = (event) => {
    if (state.recognition !== recognition) return;
    if (event.error === "no-speech") {
      state.recognitionRetryDelay = Math.min(state.recognitionRetryDelay * 2, 4000);
      setNotice(recognitionErrorMessage(event.error));
      return;
    }
    const message = recognitionErrorMessage(event.error);
    stopVoice();
    setNotice(message);
  };
  recognition.onend = () => {
    if (state.recognition !== recognition) return;
    state.recognitionActive = false;
    state.recognition = null;
    if (state.voiceSessionActive && !state.sending && !state.speaking) {
      scheduleRecognitionRestart(state.recognitionRetryDelay);
    } else if (!state.voiceSessionActive) {
      setActivity("ready", "Voice stopped");
    }
  };

  try {
    recognition.start();
  } catch {
    if (state.recognition !== recognition) return;
    state.recognitionActive = false;
    state.recognition = null;
    state.voiceSessionActive = false;
    state.voiceSessionId += 1;
    setActivity("ready", "Voice stopped");
    setNotice("The microphone could not start. Check browser permissions, then try again.");
  }
}

function startVoiceInput() {
  if (state.voiceSessionActive) return;
  if (!window.SpeechRecognition && !window.webkitSpeechRecognition) {
    setNotice("This browser does not support speech recognition. You can still type a message.");
    return;
  }
  state.voiceSessionActive = true;
  state.voiceSessionId += 1;
  state.recognitionRetryDelay = 300;
  setNotice("");
  startRecognition();
}

elements.messageForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const message = elements.messageInput.value;
  if (!message.trim()) return;
  elements.messageInput.value = "";
  sendMessage(message).catch((error) => setNotice(error.message));
});

elements.messageInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    elements.messageForm.requestSubmit();
  }
});

elements.micButton.addEventListener("click", () => {
  if (state.voiceSessionActive) {
    stopVoice();
  } else {
    startVoiceInput();
  }
});

elements.stopVoice.addEventListener("click", stopVoice);
elements.newConversation.addEventListener("click", beginNewConversation);

elements.muteVoice.addEventListener("click", () => {
  state.muted = !state.muted;
  elements.muteVoice.setAttribute("aria-pressed", String(state.muted));
  elements.muteVoice.querySelector("span").textContent = state.muted ? "Unmute" : "Mute";
  if (state.muted && "speechSynthesis" in window) {
    cancelSpeech();
    setActivity("ready", "Voice replies muted");
  }
});

elements.clearHistory.addEventListener("click", async () => {
  if (!window.confirm("Clear all saved conversations? This cannot be undone.")) return;
  stopVoice();
  elements.clearHistory.disabled = true;
  setNotice("");
  try {
    await requestJson("/api/conversations", { method: "DELETE" });
    state.conversationId = null;
    state.messages = [];
    state.pendingMessage = null;
    elements.conversationTitle.textContent = "Your conversation";
    elements.conversationSubtitle.textContent = "Speak or type in Hindi, English, or Hinglish.";
    elements.messageInput.value = "";
    setActivity("ready", "Ready when you are");
    renderMessages();
    await refreshHistory();
    setNotice("Conversation history cleared.", "success");
  } catch (error) {
    setNotice(error.message);
  } finally {
    elements.clearHistory.disabled = false;
  }
});

createVisualizer();
loadVoices();
if ("speechSynthesis" in window) {
  window.speechSynthesis.addEventListener("voiceschanged", loadVoices);
}
setActivity("ready", "Ready when you are");
renderMessages();
Promise.all([checkService(), refreshHistory()]).catch((error) => setNotice(error.message));
