"use strict";

const elements = {
  accountView: document.querySelector("#accountView"),
  accountEmail: document.querySelector("#accountEmail"),
  appNav: document.querySelector("#appNav"),
  appServiceState: document.querySelector("#appServiceState"),
  appServiceStateText: document.querySelector("#appServiceStateText"),
  assistantView: document.querySelector("#assistantView"),
  authNotice: document.querySelector("#authNotice"),
  authView: document.querySelector("#authView"),
  authBackButton: document.querySelector("#authBackButton"),
  authDescription: document.querySelector("#authDescription"),
  authHeading: document.querySelector("#authHeading"),
  clearHistory: document.querySelector("#clearHistory"),
  clearHistoryFull: document.querySelector("#clearHistoryFull"),
  conversationSubtitle: document.querySelector("#conversationSubtitle"),
  conversationTitle: document.querySelector("#conversationTitle"),
  historyListFull: document.querySelector("#historyListFull"),
  historyView: document.querySelector("#historyView"),
  historyList: document.querySelector("#historyList"),
  landingNotice: document.querySelector("#landingNotice"),
  loginPasswordToggle: document.querySelector("#loginPasswordToggle"),
  loginEmail: document.querySelector("#loginEmail"),
  loginForm: document.querySelector("#loginForm"),
  loginModeButton: document.querySelector("#loginModeButton"),
  loginPassword: document.querySelector("#loginPassword"),
  languageSelect: document.querySelector("#languageSelect"),
  messageForm: document.querySelector("#messageForm"),
  messageInput: document.querySelector("#messageInput"),
  messageList: document.querySelector("#messageList"),
  micButton: document.querySelector("#micButton"),
  mobileNavToggle: document.querySelector("#mobileNavToggle"),
  muteVoice: document.querySelector("#muteVoice"),
  newConversation: document.querySelector("#newConversation"),
  notice: document.querySelector("#notice"),
  overviewView: document.querySelector("#overviewView"),
  preferencesForm: document.querySelector("#preferencesForm"),
  profileEmail: document.querySelector("#profileEmail"),
  publicLanding: document.querySelector("#publicLanding"),
  publicNav: document.querySelector("#publicNav"),
  recentConversations: document.querySelector("#recentConversations"),
  logoutButton: document.querySelector("#logoutButton"),
  registerPasswordToggle: document.querySelector("#registerPasswordToggle"),
  registerEmail: document.querySelector("#registerEmail"),
  registerForm: document.querySelector("#registerForm"),
  registerModeButton: document.querySelector("#registerModeButton"),
  registerPassword: document.querySelector("#registerPassword"),
  sendButton: document.querySelector("#sendButton"),
  serviceNotice: document.querySelector("#serviceNotice"),
  serviceState: document.querySelector("#serviceState"),
  serviceStateText: document.querySelector("#serviceStateText"),
  settingsLanguageSelect: document.querySelector("#settingsLanguageSelect"),
  settingsNotice: document.querySelector("#settingsNotice"),
  settingsVoiceSelect: document.querySelector("#settingsVoiceSelect"),
  siteHeader: document.querySelector("#siteHeader"),
  screenDescription: document.querySelector("#screenDescription"),
  screenTitle: document.querySelector("#screenTitle"),
  stopVoice: document.querySelector("#stopVoice"),
  visualizer: document.querySelector("#visualizer"),
  voiceSelect: document.querySelector("#voiceSelect"),
  voiceStage: document.querySelector("#voiceStage"),
  voiceStatus: document.querySelector("#voiceStatus"),
  workspace: document.querySelector("#workspace"),
  userInitials: document.querySelector("#userInitials"),
};

const AUTH_TOKEN_STORAGE_KEY = "ckmhto.access-token";
let storedAccessToken = null;
try {
  storedAccessToken = window.sessionStorage.getItem(AUTH_TOKEN_STORAGE_KEY);
} catch {
  storedAccessToken = null;
}

const state = {
  accessToken: storedAccessToken,
  conversationId: null,
  conversations: [],
  messages: [],
  muted: false,
  pendingMessage: null,
  preferredVoice: "",
  recognition: null,
  recognitionActive: false,
  recognitionRestartTimer: null,
  recognitionRetryDelay: 300,
  recognitionStopPromise: null,
  sending: false,
  speaking: false,
  speechCompletion: null,
  speechUtterance: null,
  user: null,
  voices: [],
  voiceSessionActive: false,
  voiceSessionId: 0,
};

const VOICE_SETTINGS_STORAGE_KEY = "ckmhto.voice-settings";
const allowedLanguages = new Set(["hinglish", "hi-IN", "en-IN", "en-US"]);

function readVoicePreferences() {
  try {
    const stored = window.localStorage.getItem(VOICE_SETTINGS_STORAGE_KEY);
    if (!stored) return;
    const preferences = JSON.parse(stored);
    if (allowedLanguages.has(preferences.language)) {
      elements.languageSelect.value = preferences.language;
      elements.settingsLanguageSelect.value = preferences.language;
    }
    if (typeof preferences.voice === "string") {
      state.preferredVoice = preferences.voice;
    }
  } catch {
    state.preferredVoice = "";
  }
}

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

const markdownRenderer = typeof window.markdownit === "function"
  ? window.markdownit({ html: false, linkify: true, breaks: true })
  : null;
const markdownSanitizerConfig = {
  ALLOWED_TAGS: [
    "a", "blockquote", "br", "code", "del", "em", "h1", "h2", "h3",
    "h4", "h5", "h6", "hr", "li", "ol", "p", "pre", "s", "strong",
    "table", "tbody", "td", "th", "thead", "tr", "ul",
  ],
  ALLOWED_ATTR: ["href", "title", "class", "colspan", "rowspan"],
  ALLOW_DATA_ATTR: false,
  ALLOW_ARIA_ATTR: false,
};

function renderMarkdown(container, content) {
  const source = typeof content === "string" ? content : "";
  if (!markdownRenderer || typeof window.DOMPurify?.sanitize !== "function") {
    container.textContent = source;
    setNotice("Markdown formatting could not load. Reload the page to try again.");
    return;
  }

  const rendered = markdownRenderer.render(source);
  container.innerHTML = window.DOMPurify.sanitize(rendered, markdownSanitizerConfig);
  container.querySelectorAll("table").forEach((table) => {
    const wrapper = document.createElement("div");
    wrapper.className = "markdown-table-wrap";
    table.parentNode.insertBefore(wrapper, table);
    wrapper.append(table);
  });
}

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
    const headers = {
      Accept: "application/json",
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      ...options.headers,
    };
    if (state.accessToken) {
      headers.Authorization = `Bearer ${state.accessToken}`;
    }
    response = await fetch(path, {
      ...options,
      headers,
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

  if (
    response.status === 401
    && path !== "/api/auth/login"
    && path !== "/api/auth/register"
  ) {
    showAuth("Your session expired. Sign in again to continue.");
  }

  if (!response.ok) {
    const detail = Array.isArray(payload.detail)
      ? payload.detail.map((item) => item.msg).filter(Boolean).join(" ")
      : payload.detail;
    throw new Error(detail || `The request failed (${response.status}).`);
  }
  return payload;
}

function setAuthNotice(message) {
  elements.authNotice.textContent = message;
  elements.authNotice.hidden = !message;
}

function setAuthMode(mode) {
  const isLogin = mode === "login";
  elements.loginForm.hidden = !isLogin;
  elements.registerForm.hidden = isLogin;
  elements.loginModeButton.setAttribute("aria-pressed", String(isLogin));
  elements.registerModeButton.setAttribute("aria-pressed", String(!isLogin));
  elements.authHeading.textContent = isLogin ? "Welcome back" : "Create your account";
  elements.authDescription.textContent = isLogin
    ? "Sign in to continue to your private voice workspace."
    : "Create an account to keep your conversations together.";
  setAuthNotice("");
}

function resetPasswordVisibility(form) {
  form.querySelectorAll(".password-toggle").forEach((button) => {
    const input = document.getElementById(button.getAttribute("aria-controls"));
    if (input) input.type = "password";
    button.textContent = "Show";
    button.setAttribute("aria-pressed", "false");
  });
}

function togglePasswordVisibility(input, button) {
  const visible = input.type === "password";
  input.type = visible ? "text" : "password";
  button.textContent = visible ? "Hide" : "Show";
  button.setAttribute("aria-pressed", String(visible));
}

function syncVoiceSettings() {
  elements.settingsLanguageSelect.value = elements.languageSelect.value;
  elements.settingsVoiceSelect.value = state.preferredVoice;
  elements.profileEmail.textContent = state.user?.email || "";
  elements.userInitials.textContent = state.user?.email?.charAt(0).toUpperCase() || "C";
}

function saveVoicePreferences(event) {
  event.preventDefault();
  const language = elements.settingsLanguageSelect.value;
  const voice = elements.settingsVoiceSelect.value;
  if (!allowedLanguages.has(language)) {
    elements.settingsNotice.textContent = "Choose a supported speech language.";
    return;
  }
  try {
    window.localStorage.setItem(VOICE_SETTINGS_STORAGE_KEY, JSON.stringify({ language, voice }));
    state.preferredVoice = voice;
    elements.languageSelect.value = language;
    elements.voiceSelect.value = voice;
    elements.settingsNotice.textContent = "Voice preferences saved in this browser.";
  } catch {
    elements.settingsNotice.textContent = "Preferences could not be saved in this browser.";
  }
}

function showLanding(message = "") {
  stopVoice();
  state.user = null;
  state.accessToken = null;
  state.conversations = [];
  try {
    window.sessionStorage.removeItem(AUTH_TOKEN_STORAGE_KEY);
  } catch {
    // Keep the in-memory session cleared when browser storage is unavailable.
  }
  resetConversationView();
  elements.siteHeader.hidden = false;
  elements.publicLanding.hidden = false;
  elements.authView.hidden = true;
  elements.workspace.hidden = true;
  elements.accountEmail.hidden = true;
  elements.logoutButton.hidden = true;
  elements.landingNotice.textContent = message;
  elements.landingNotice.hidden = !message;
  elements.mobileNavToggle.setAttribute("aria-expanded", "false");
  elements.mobileNavToggle.setAttribute("aria-label", "Open navigation");
  elements.siteHeader.classList.remove("nav-open");
  window.scrollTo({ top: 0, behavior: "auto" });
}

function showScreen(screenName) {
  const screens = {
    assistant: elements.assistantView,
    overview: elements.overviewView,
    history: elements.historyView,
    account: elements.accountView,
  };
  if (!screens[screenName]) return;

  Object.entries(screens).forEach(([name, screen]) => {
    screen.hidden = name !== screenName;
  });
  elements.appNav.querySelectorAll("[data-screen]").forEach((button) => {
    const active = button.dataset.screen === screenName;
    button.classList.toggle("active", active);
    button.setAttribute("aria-current", active ? "page" : "false");
  });

  const labels = {
    assistant: ["Voice workspace", "Your private space for natural conversations."],
    overview: ["Overview", "A clear view of your saved conversations."],
    history: ["Conversation history", "Return to a conversation whenever you need it."],
    account: ["Account settings", "Your profile and browser-local voice preferences."],
  };
  [elements.screenTitle.textContent, elements.screenDescription.textContent] = labels[screenName];
  elements.newConversation.hidden = screenName !== "assistant";
  elements.clearHistory.hidden = screenName !== "assistant";
  elements.clearHistoryFull.hidden = screenName !== "history";
  if (screenName === "assistant") {
    elements.messageInput.focus({ preventScroll: true });
  }
}

function resetConversationView() {
  state.conversationId = null;
  state.messages = [];
  state.pendingMessage = null;
  elements.conversationTitle.textContent = "Your conversation";
  elements.conversationSubtitle.textContent = "Speak or type in Hindi, English, or Hinglish.";
  elements.messageInput.value = "";
  setNotice("");
  renderMessages();
}

function showAuth(message = "", mode = "login") {
  stopVoice();
  state.user = null;
  state.accessToken = null;
  state.conversations = [];
  try {
    window.sessionStorage.removeItem(AUTH_TOKEN_STORAGE_KEY);
  } catch {
    // The in-memory token is still cleared when browser storage is unavailable.
  }
  resetConversationView();
  elements.siteHeader.hidden = true;
  elements.publicLanding.hidden = true;
  elements.workspace.hidden = true;
  elements.authView.hidden = false;
  elements.accountEmail.hidden = true;
  elements.logoutButton.hidden = true;
  elements.landingNotice.hidden = true;
  setAuthMode(mode);
  setAuthNotice(message);
  (mode === "register" ? elements.registerEmail : elements.loginEmail).focus({ preventScroll: true });
}

async function showWorkspace(user) {
  state.user = user;
  resetConversationView();
  elements.siteHeader.hidden = true;
  elements.publicLanding.hidden = true;
  elements.accountEmail.textContent = user.email;
  elements.accountEmail.hidden = false;
  elements.profileEmail.textContent = user.email;
  elements.userInitials.textContent = user.email.charAt(0).toUpperCase();
  elements.logoutButton.hidden = false;
  elements.authView.hidden = true;
  elements.workspace.hidden = false;
  elements.landingNotice.hidden = true;
  showScreen("assistant");
  syncVoiceSettings();
  setAuthNotice("");
  try {
    await refreshHistory();
    renderOverview();
  } catch (error) {
    setNotice(error.message);
  }
}

async function submitAuthentication(event, mode) {
  event.preventDefault();
  const form = event.currentTarget;
  const submitButton = form.querySelector('button[type="submit"]');
  const email = mode === "login" ? elements.loginEmail.value : elements.registerEmail.value;
  const password = mode === "login" ? elements.loginPassword.value : elements.registerPassword.value;
  if (!form.checkValidity()) {
    form.reportValidity();
    return;
  }
  const idleLabel = submitButton.textContent;
  submitButton.disabled = true;
  submitButton.textContent = mode === "login" ? "Signing in…" : "Creating account…";
  form.setAttribute("aria-busy", "true");
  setAuthNotice("");
  try {
    const result = await requestJson(`/api/auth/${mode}`, {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
    state.accessToken = result.access_token;
    try {
      window.sessionStorage.setItem(AUTH_TOKEN_STORAGE_KEY, result.access_token);
    } catch {
      setAuthNotice("Browser session storage is unavailable; this sign-in will not survive a refresh.");
    }
    form.reset();
    resetPasswordVisibility(form);
    await showWorkspace(result.user);
  } catch (error) {
    setAuthNotice(error.message);
  } finally {
    submitButton.disabled = false;
    submitButton.textContent = idleLabel;
    form.removeAttribute("aria-busy");
  }
}

function signOut() {
  showLanding("You have signed out.");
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

  const copy = document.createElement("div");
  copy.className = "message-copy";
  renderMarkdown(copy, message.content);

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

function renderHistoryItems(container, conversations, emptyText, itemClass, recent = false) {
  const fragment = document.createDocumentFragment();
  if (conversations.length === 0) {
    const empty = document.createElement("p");
    empty.className = recent || itemClass === "history-row" ? "empty-state" : "history-empty";
    empty.textContent = emptyText;
    fragment.append(empty);
  } else {
    conversations.forEach((conversation) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = itemClass;
      if (recent) {
        const title = document.createElement("span");
        title.textContent = conversation.title;
        const date = document.createElement("small");
        date.textContent = formatTime(conversation.updated_at || conversation.created_at) || "Saved conversation";
        button.append(title, date);
      } else {
        button.textContent = conversation.title;
      }
      button.title = conversation.title;
      button.dataset.conversationId = conversation.id;
      button.setAttribute("aria-current", String(conversation.id === state.conversationId));
      button.addEventListener("click", () => loadConversation(conversation.id));
      fragment.append(button);
    });
  }
  container.replaceChildren(fragment);
}

function renderHistory(conversations) {
  state.conversations = conversations;
  renderHistoryItems(
    elements.historyList,
    conversations,
    "Your saved conversations will appear here.",
    "history-item",
  );
  renderHistoryItems(
    elements.historyListFull,
    conversations,
    "No saved conversations yet. Start a conversation in your voice workspace.",
    "history-row",
  );
  renderHistoryItems(
    elements.recentConversations,
    conversations.slice(0, 3),
    "Your recent conversations will appear here.",
    "recent-item",
    true,
  );
  renderOverview();
}

function renderOverview() {
  renderHistoryItems(
    elements.recentConversations,
    state.conversations.slice(0, 3),
    "Your recent conversations will appear here.",
    "recent-item",
    true,
  );
}

async function refreshHistory() {
  const result = await requestJson("/api/conversations?limit=50");
  renderHistory(result.conversations);
}

async function checkService() {
  try {
    const health = await requestJson("/api/health");
    const isReady = Boolean(health.groq_configured);
    const label = isReady ? "AI service ready" : "AI setup needed";
    elements.serviceState.dataset.state = isReady ? "ready" : "error";
    elements.serviceStateText.textContent = label;
    elements.appServiceState.dataset.state = isReady ? "ready" : "error";
    elements.appServiceStateText.textContent = label;
    elements.serviceNotice.hidden = false;
    elements.serviceNotice.textContent = isReady
      ? `Groq model: ${health.model}. Requests may be subject to your account's pricing and rate limits.`
      : "Add GROQ_API_KEY to your local .env file to enable AI replies. Voice transcription and typing remain available.";
  } catch (error) {
    elements.serviceState.dataset.state = "error";
    elements.serviceStateText.textContent = "Server unavailable";
    elements.appServiceState.dataset.state = "error";
    elements.appServiceStateText.textContent = "Server unavailable";
    elements.serviceNotice.hidden = false;
    elements.serviceNotice.textContent = "The assistant service could not be reached. Check the server and try again.";
    setNotice(error.message);
    elements.landingNotice.textContent = "The assistant service could not be reached. Check your connection and try again.";
    elements.landingNotice.hidden = false;
  }
}

async function bootstrapAuthentication() {
  if (!state.accessToken) {
    showLanding();
    return;
  }
  try {
    const user = await requestJson("/api/auth/me");
    await showWorkspace(user);
  } catch {
    if (state.accessToken) {
      showAuth("Your session is no longer valid. Sign in again.");
    }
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
    elements.conversationSubtitle.textContent = `${conversation.messages.length} messages · saved to your account`;
    renderMessages();
    showScreen("assistant");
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
    elements.conversationSubtitle.textContent = "Saved to your account · select another conversation from history.";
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
    elements.settingsVoiceSelect.replaceChildren(new Option("Speech output unavailable", ""));
    elements.voiceSelect.disabled = true;
    elements.settingsVoiceSelect.disabled = true;
    return;
  }

  state.voices = window.speechSynthesis.getVoices();
  const options = [new Option("System default", "")];
  state.voices.forEach((voice) => {
    const option = new Option(`${voice.name} (${voice.lang})`, voice.name);
    options.push(option);
  });
  const currentVoice = elements.voiceSelect.value || state.preferredVoice;
  const availableVoice = state.voices.some((voice) => voice.name === currentVoice);
  elements.voiceSelect.replaceChildren(...options.map((option) => option.cloneNode(true)));
  elements.settingsVoiceSelect.replaceChildren(...options);
  if (availableVoice) {
    elements.voiceSelect.value = currentVoice;
    elements.settingsVoiceSelect.value = currentVoice;
  } else {
    state.preferredVoice = "";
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
elements.loginModeButton.addEventListener("click", () => setAuthMode("login"));
elements.registerModeButton.addEventListener("click", () => setAuthMode("register"));
elements.loginForm.addEventListener("submit", (event) => submitAuthentication(event, "login"));
elements.registerForm.addEventListener("submit", (event) => submitAuthentication(event, "register"));
elements.logoutButton.addEventListener("click", signOut);
elements.authBackButton.addEventListener("click", () => showLanding());
elements.workspace.addEventListener("click", (event) => {
  const button = event.target.closest("[data-screen]");
  if (button) showScreen(button.dataset.screen);
  if (event.target.closest('[data-action="logout"]')) signOut();
});
elements.loginPasswordToggle.addEventListener("click", () => {
  togglePasswordVisibility(elements.loginPassword, elements.loginPasswordToggle);
});
elements.registerPasswordToggle.addEventListener("click", () => {
  togglePasswordVisibility(elements.registerPassword, elements.registerPasswordToggle);
});
elements.preferencesForm.addEventListener("submit", saveVoicePreferences);
elements.languageSelect.addEventListener("change", () => {
  elements.settingsLanguageSelect.value = elements.languageSelect.value;
});
elements.voiceSelect.addEventListener("change", () => {
  state.preferredVoice = elements.voiceSelect.value;
  elements.settingsVoiceSelect.value = state.preferredVoice;
});
elements.mobileNavToggle.addEventListener("click", () => {
  const isExpanded = elements.mobileNavToggle.getAttribute("aria-expanded") === "true";
  elements.mobileNavToggle.setAttribute("aria-expanded", String(!isExpanded));
  elements.mobileNavToggle.setAttribute("aria-label", isExpanded ? "Open navigation" : "Close navigation");
  elements.siteHeader.classList.toggle("nav-open", !isExpanded);
});
elements.publicNav.addEventListener("click", (event) => {
  if (event.target.closest("a")) {
    elements.mobileNavToggle.setAttribute("aria-expanded", "false");
    elements.mobileNavToggle.setAttribute("aria-label", "Open navigation");
    elements.siteHeader.classList.remove("nav-open");
  }
});
document.querySelectorAll('[data-auth-mode]').forEach((button) => {
  button.addEventListener("click", () => showAuth("", button.dataset.authMode));
});

elements.muteVoice.addEventListener("click", () => {
  state.muted = !state.muted;
  elements.muteVoice.setAttribute("aria-pressed", String(state.muted));
  elements.muteVoice.querySelector("span").textContent = state.muted ? "Unmute" : "Mute";
  if (state.muted) {
    if ("speechSynthesis" in window) cancelSpeech();
    setActivity("ready", "Voice replies muted");
  } else if (!state.voiceSessionActive) {
    setActivity("ready", "Voice replies enabled");
  }
});

async function clearConversationHistory() {
  if (!window.confirm("Clear all your saved conversations? This cannot be undone.")) return;
  stopVoice();
  elements.clearHistory.disabled = true;
  elements.clearHistoryFull.disabled = true;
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
    elements.clearHistoryFull.disabled = false;
  }
}

elements.clearHistory.addEventListener("click", clearConversationHistory);
elements.clearHistoryFull.addEventListener("click", clearConversationHistory);

readVoicePreferences();
createVisualizer();
loadVoices();
if ("speechSynthesis" in window) {
  window.speechSynthesis.addEventListener("voiceschanged", loadVoices);
}
setActivity("ready", "Ready when you are");
renderMessages();
checkService();
bootstrapAuthentication();
