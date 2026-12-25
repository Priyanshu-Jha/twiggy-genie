import { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

const API_BASE = import.meta.env.VITE_API_BASE || "http://localhost:8000";

const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
const DIETS = ["veg", "jain", "eggetarian", "nonveg"];

const QUICK_CHIPS = [
  "Order something spicy under ₹300 in 30 mins",
  "Show me top rated restaurants here",
  "Bhai kuch veg aur light bhej do",
  "Yes, place the order",
];

function stripMarkdownForSpeech(text) {
  return (text || "")
    .replace(/[*#`|]+/g, " ")
    .replace(/-{3,}/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

function parseAllergens(raw) {
  return raw
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
}

async function readErrorMessage(res) {
  try {
    const data = await res.json();
    if (typeof data?.detail === "string") return data.detail;
    if (data?.detail?.message) return data.detail.message;
    if (Array.isArray(data?.detail) && data.detail[0]?.msg) return data.detail[0].msg;
    if (data?.message) return data.message;
  } catch {
    return `Request failed (HTTP ${res.status})`;
  }
  return `Request failed (HTTP ${res.status})`;
}

export default function App() {
  const [token, setToken] = useState(localStorage.getItem("twiggy_token") || "");
  const [profile, setProfile] = useState(null);
  const [authTab, setAuthTab] = useState("demo");
  const [authError, setAuthError] = useState("");
  const [authBusy, setAuthBusy] = useState(false);

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [address, setAddress] = useState("City Center");
  const [diet, setDiet] = useState("veg");
  const [allergens, setAllergens] = useState("peanut");
  const [city, setCity] = useState("Bengaluru");
  const [budget, setBudget] = useState(500);

  const [editingProfile, setEditingProfile] = useState(false);
  const [editCity, setEditCity] = useState("Bengaluru");
  const [editAddress, setEditAddress] = useState("");
  const [editDiet, setEditDiet] = useState("veg");
  const [editAllergens, setEditAllergens] = useState("");
  const [editBudget, setEditBudget] = useState(500);
  const [profileError, setProfileError] = useState("");
  const [profileNotice, setProfileNotice] = useState("");
  const [profileSaving, setProfileSaving] = useState(false);

  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [cart, setCart] = useState({ items: [], subtotal: 0, estimated_eta_minutes: 0 });
  const [activeOrder, setActiveOrder] = useState(null);
  const [listening, setListening] = useState(false);
  const [ttsEnabled, setTtsEnabled] = useState(false);
  const [voiceStatus, setVoiceStatus] = useState("");

  const endRef = useRef(null);
  const trackingAbortRef = useRef(null);
  const ttsEnabledRef = useRef(false);

  useEffect(() => {
    ttsEnabledRef.current = ttsEnabled;
    if (!ttsEnabled && typeof window !== "undefined" && window.speechSynthesis) {
      window.speechSynthesis.cancel();
    }
  }, [ttsEnabled]);

  useEffect(() => {
    return () => {
      if (typeof window !== "undefined" && window.speechSynthesis) {
        window.speechSynthesis.cancel();
      }
      trackingAbortRef.current?.abort();
    };
  }, []);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  useEffect(() => {
    if (!token) return;
    let cancelled = false;

    async function loadSession() {
      try {
        const [profileRes, cartRes] = await Promise.all([
          fetch(`${API_BASE}/api/profile`, { headers: { Authorization: `Bearer ${token}` } }),
          fetch(`${API_BASE}/api/cart`, { headers: { Authorization: `Bearer ${token}` } }),
        ]);

        if (!profileRes.ok) {
          if (profileRes.status === 401 && !cancelled) {
            localStorage.removeItem("twiggy_token");
            setToken("");
            setProfile(null);
            setAuthError("Session expired. Please start a new session or log in.");
          } else if (!cancelled) {
            setAuthError(await readErrorMessage(profileRes));
          }
          return;
        }

        const profileData = await profileRes.json();
        if (!cancelled) {
          setProfile(profileData);
          setEditCity(profileData.city);
          setEditAddress(profileData.address);
          setEditDiet(profileData.diet);
          setEditAllergens((profileData.allergens || []).join(", "));
          setEditBudget(profileData.budget);
        }

        if (cartRes.ok) {
          const cartData = await cartRes.json();
          if (!cancelled) setCart(cartData);
        }
      } catch (err) {
        if (!cancelled) {
          setAuthError(err?.message || "Failed to connect to backend.");
        }
      }
    }

    loadSession();
    return () => {
      cancelled = true;
    };
  }, [token]);

  function speakText(text) {
    if (!ttsEnabledRef.current || typeof window === "undefined" || !window.speechSynthesis) {
      return;
    }
    const cleaned = stripMarkdownForSpeech(text);
    if (!cleaned) return;
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(cleaned);
    utterance.lang = "en-IN";
    window.speechSynthesis.speak(utterance);
  }

  function applySessionToken(nextToken) {
    trackingAbortRef.current?.abort();
    localStorage.setItem("twiggy_token", nextToken);
    setToken(nextToken);
    setMessages([]);
    setCart({ items: [], subtotal: 0, estimated_eta_minutes: 0 });
    setActiveOrder(null);
    setVoiceStatus("");
    setEditingProfile(false);
    setProfileError("");
    setProfileNotice("");
    setAuthError("");
  }

  async function startSession(e) {
    e.preventDefault();
    setAuthError("");
    setAuthBusy(true);

    try {
      let url = `${API_BASE}/api/eval/token`;
      let payload = {
        diet,
        allergens: parseAllergens(allergens),
        city,
        budget: Number(budget),
      };

      if (authTab === "signup") {
        url = `${API_BASE}/api/auth/signup`;
        payload = {
          email: email.trim(),
          password,
          name: name.trim() || "Twiggy User",
          city,
          address: address.trim() || "City Center",
          diet,
          allergens: parseAllergens(allergens),
          budget: Number(budget),
        };
      } else if (authTab === "login") {
        url = `${API_BASE}/api/auth/login`;
        payload = {
          email: email.trim(),
          password,
        };
      }

      const res = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      if (!res.ok) {
        setAuthError(await readErrorMessage(res));
        return;
      }

      const data = await res.json();
      if (!data?.token) {
        setAuthError("Authentication succeeded but no token was returned.");
        return;
      }
      applySessionToken(data.token);
    } catch (err) {
      setAuthError(err?.message || "Network error while starting session.");
    } finally {
      setAuthBusy(false);
    }
  }

  async function saveProfile(e) {
    e.preventDefault();
    setProfileError("");
    setProfileNotice("");
    setProfileSaving(true);

    try {
      const res = await fetch(`${API_BASE}/api/profile`, {
        method: "PATCH",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          city: editCity,
          address: editAddress.trim() || "City Center",
          diet: editDiet,
          allergens: parseAllergens(editAllergens),
          budget: Number(editBudget),
        }),
      });

      if (!res.ok) {
        setProfileError(await readErrorMessage(res));
        return;
      }

      const updated = await res.json();
      setProfile(updated);
      setEditCity(updated.city);
      setEditAddress(updated.address);
      setEditDiet(updated.diet);
      setEditAllergens((updated.allergens || []).join(", "));
      setEditBudget(updated.budget);
      setEditingProfile(false);
      setProfileNotice("Profile updated.");
    } catch (err) {
      setProfileError(err?.message || "Failed to save profile.");
    } finally {
      setProfileSaving(false);
    }
  }

  function startOrderTracking(orderId) {
    trackingAbortRef.current?.abort();
    const controller = new AbortController();
    trackingAbortRef.current = controller;

    fetch(`${API_BASE}/api/orders/${orderId}/stream`, {
      headers: { Authorization: `Bearer ${token}` },
      signal: controller.signal,
    })
      .then(async (res) => {
        if (!res.ok || !res.body) {
          throw new Error(await readErrorMessage(res));
        }

        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";

        const processFrame = (frame) => {
          for (const rawLine of frame.split("\n")) {
            const line = rawLine.trim();
            if (!line.startsWith("data:")) continue;
            try {
              const payload = JSON.parse(line.slice(5).trim());
              setActiveOrder(payload);
            } catch {
              continue;
            }
          }
        };

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          const parts = buffer.split("\n\n");
          buffer = parts.pop() || "";
          for (const part of parts) {
            processFrame(part);
          }
        }

        if (buffer.trim()) {
          processFrame(buffer);
        }
      })
      .catch((err) => {
        if (err?.name !== "AbortError") {
          setVoiceStatus(`Order tracking error: ${err?.message || "stream disconnected"}`);
        }
      });
  }

  function replaceLastAssistant(content, isError = false) {
    setMessages((prev) => {
      const next = [...prev];
      const last = next[next.length - 1];
      if (last?.role === "assistant") {
        next[next.length - 1] = { ...last, content, isError };
      } else {
        next.push({ role: "assistant", content, isError });
      }
      return next;
    });
  }

  async function sendMessage(textOverride) {
    const text = (textOverride ?? input).trim();
    if (!text || loading) return;
    setInput("");
    setLoading(true);
    setVoiceStatus("");

    const userMsg = { role: "user", content: text };
    const historyForApi = [
      ...messages.filter((m) => (m.role === "user" || m.role === "assistant") && m.content && !m.isError),
      userMsg,
    ].map(({ role, content }) => ({ role, content }));

    setMessages((prev) => [...prev, userMsg, { role: "assistant", content: "" }]);

    let assistantAccum = "";
    let hadError = false;

    const processEventBlock = (block) => {
      for (const rawLine of block.split("\n")) {
        const line = rawLine.trim();
        if (!line.startsWith("data:")) continue;
        let ev;
        try {
          ev = JSON.parse(line.slice(5).trim());
        } catch {
          continue;
        }

        if (ev.type === "token") {
          assistantAccum += ev.content;
          replaceLastAssistant(assistantAccum, false);
        } else if (ev.type === "tool_end") {
          setMessages((prev) => {
            const next = [...prev];
            const last = next.pop();
            next.push({ role: "tool", name: ev.name, args: ev.args, result: ev.result });
            next.push(last);
            return next;
          });
          if (ev.name === "place_order" && ev.result?.order_id) {
            setActiveOrder(ev.result);
            startOrderTracking(ev.result.order_id);
          }
        } else if (ev.type === "cart_update") {
          setCart(ev.cart);
        } else if (ev.type === "error") {
          hadError = true;
          replaceLastAssistant(`Error: ${ev.message}`, true);
        }
      }
    };

    try {
      const res = await fetch(`${API_BASE}/api/chat/stream`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ messages: historyForApi }),
      });

      if (!res.ok || !res.body) {
        hadError = true;
        replaceLastAssistant(`Error: ${await readErrorMessage(res)}`, true);
        return;
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const parts = buffer.split("\n\n");
        buffer = parts.pop() || "";
        for (const part of parts) {
          processEventBlock(part);
        }
      }

      if (buffer.trim()) {
        processEventBlock(buffer);
      }

      if (!hadError && assistantAccum.trim()) {
        speakText(assistantAccum);
      }
    } catch (err) {
      replaceLastAssistant(`Error: ${err?.message || "Connection lost while streaming reply."}`, true);
    } finally {
      setLoading(false);
    }
  }

  function startVoice() {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      setVoiceStatus("Voice input requires Chrome or Edge.");
      return;
    }

    try {
      const rec = new SpeechRecognition();
      rec.lang = "en-IN";
      rec.onstart = () => {
        setListening(true);
        setVoiceStatus("Listening...");
      };
      rec.onend = () => {
        setListening(false);
      };
      rec.onerror = (e) => {
        setListening(false);
        if (e.error === "not-allowed" || e.error === "permission-denied") {
          setVoiceStatus("Microphone permission denied. Please allow mic access.");
        } else if (e.error === "network" || e.error === "service-not-allowed") {
          setVoiceStatus("Voice input unavailable in this browser (try Chrome or Edge).");
        } else if (e.error === "no-speech") {
          setVoiceStatus("No speech detected. Please try again.");
        } else {
          setVoiceStatus(`Voice input error: ${e.error || "unknown error"}.`);
        }
      };
      rec.onresult = (e) => {
        const transcript = e.results?.[0]?.[0]?.transcript || "";
        setInput(transcript);
        setVoiceStatus("");
      };
      rec.start();
    } catch (err) {
      setListening(false);
      setVoiceStatus(`Voice input error: ${err?.message || "unable to start microphone"}.`);
    }
  }

  function switchProfile() {
    if (typeof window !== "undefined" && window.speechSynthesis) {
      window.speechSynthesis.cancel();
    }
    trackingAbortRef.current?.abort();
    localStorage.removeItem("twiggy_token");
    setToken("");
    setProfile(null);
    setMessages([]);
    setCart({ items: [], subtotal: 0, estimated_eta_minutes: 0 });
    setActiveOrder(null);
    setEditingProfile(false);
    setVoiceStatus("");
    setAuthError("");
  }

  if (!token || !profile) {
    return (
      <div style={{ maxWidth: 440, margin: "64px auto", padding: 24 }} className="card">
        <h2 style={{ color: "#f97316", marginTop: 0 }}>Twiggy Genie</h2>
        <p style={{ fontSize: 13, color: "#94a3b8", marginTop: 0 }}>
          Start a quick demo session or sign in with your account.
        </p>

        <div className="tabs">
          <button
            type="button"
            className={`tab ${authTab === "demo" ? "active" : ""}`}
            onClick={() => {
              setAuthTab("demo");
              setAuthError("");
            }}
          >
            Quick Demo
          </button>
          <button
            type="button"
            className={`tab ${authTab === "signup" ? "active" : ""}`}
            onClick={() => {
              setAuthTab("signup");
              setAuthError("");
            }}
          >
            Sign Up
          </button>
          <button
            type="button"
            className={`tab ${authTab === "login" ? "active" : ""}`}
            onClick={() => {
              setAuthTab("login");
              setAuthError("");
            }}
          >
            Log In
          </button>
        </div>

        <form onSubmit={startSession} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          {(authTab === "signup" || authTab === "login") && (
            <>
              <label className="field">
                Email
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                />
              </label>
              <label className="field">
                Password
                <input
                  type="password"
                  required
                  minLength={authTab === "signup" ? 6 : 1}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder={authTab === "signup" ? "At least 6 characters" : "Password"}
                />
              </label>
            </>
          )}

          {authTab === "signup" && (
            <>
              <label className="field">
                Name
                <input
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Twiggy User"
                />
              </label>
              <label className="field">
                Delivery Address
                <input
                  value={address}
                  onChange={(e) => setAddress(e.target.value)}
                  placeholder="MG Road, Indiranagar"
                />
              </label>
            </>
          )}

          {(authTab === "demo" || authTab === "signup") && (
            <>
              <label className="field">
                City
                <select value={city} onChange={(e) => setCity(e.target.value)}>
                  {CITIES.map((c) => (
                    <option key={c} value={c}>{c}</option>
                  ))}
                </select>
              </label>
              <label className="field">
                Diet
                <select value={diet} onChange={(e) => setDiet(e.target.value)}>
                  {DIETS.map((d) => (
                    <option key={d} value={d}>{d}</option>
                  ))}
                </select>
              </label>
              <label className="field">
                Allergens (comma-separated)
                <input value={allergens} onChange={(e) => setAllergens(e.target.value)} />
              </label>
              <label className="field">
                Default Budget (₹)
                <input
                  type="number"
                  min={50}
                  value={budget}
                  onChange={(e) => setBudget(e.target.value)}
                />
              </label>
            </>
          )}

          {authError && <div className="error-banner">{authError}</div>}

          <button className="btn" type="submit" disabled={authBusy}>
            {authBusy
              ? "Please wait..."
              : authTab === "signup"
                ? "Create Account"
                : authTab === "login"
                  ? "Log In"
                  : "Start Ordering with Genie"}
          </button>
        </form>
      </div>
    );
  }

  return (
    <div className="layout">
      <div className="chat-col">
        <div className="header">
          <h1>Twiggy Genie</h1>
          <div className="header-actions">
            <button
              type="button"
              className={`btn small ${ttsEnabled ? "active" : "secondary"}`}
              onClick={() => setTtsEnabled((v) => !v)}
              title="Speak completed assistant replies"
            >
              Voice Reply: {ttsEnabled ? "On" : "Off"}
            </button>
            <button type="button" className="btn secondary small" onClick={switchProfile}>
              Switch Profile
            </button>
          </div>
        </div>

        <div className="messages">
          {messages.map((m, i) =>
            m.role === "tool" ? (
              <details key={i} className="tool-box">
                <summary>Tool: {m.name}({JSON.stringify(m.args)})</summary>
                <pre>{JSON.stringify(m.result, null, 2)}</pre>
              </details>
            ) : m.role === "assistant" ? (
              <div key={i} className={`msg assistant ${m.isError ? "error-msg" : ""}`}>
                {m.content ? (
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>{m.content}</ReactMarkdown>
                ) : loading && i === messages.length - 1 ? (
                  "Thinking..."
                ) : (
                  ""
                )}
              </div>
            ) : (
              <div key={i} className="msg user">
                {m.content}
              </div>
            )
          )}
          <div ref={endRef} />
        </div>

        <div className="chips">
          {QUICK_CHIPS.map((c) => (
            <button key={c} className="chip" onClick={() => sendMessage(c)}>
              {c}
            </button>
          ))}
        </div>

        {voiceStatus && <div className="voice-status">{voiceStatus}</div>}

        <div className="input-bar">
          <button
            type="button"
            className={`btn ${listening ? "active" : "secondary"}`}
            onClick={startVoice}
            title="Voice Ordering"
          >
            {listening ? "Listening..." : "Mic"}
          </button>
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && sendMessage()}
            placeholder="Ask Genie to order food (English or Hinglish)..."
          />
          <button type="button" className="btn" onClick={() => sendMessage()} disabled={loading}>
            Send
          </button>
        </div>
      </div>

      <div className="side-col">
        <div className="card">
          <div className="card-header">
            <h3>Your Profile</h3>
            <button
              type="button"
              className="btn secondary small"
              onClick={() => {
                setProfileError("");
                setProfileNotice("");
                setEditCity(profile.city);
                setEditAddress(profile.address);
                setEditDiet(profile.diet);
                setEditAllergens((profile.allergens || []).join(", "));
                setEditBudget(profile.budget);
                setEditingProfile((v) => !v);
              }}
            >
              {editingProfile ? "Cancel" : "Edit Profile"}
            </button>
          </div>

          <div>
            <span className="badge">{profile.city}</span>
            <span className="badge">Diet: {profile.diet}</span>
            <span className="badge">Budget: ₹{profile.budget}</span>
          </div>
          <div style={{ fontSize: 12, color: "#94a3b8", marginTop: 6 }}>
            Address: {profile.address}
          </div>
          <div style={{ fontSize: 12, color: "#94a3b8", marginTop: 4 }}>
            Allergens: {profile.allergens.length ? profile.allergens.join(", ") : "None"}
          </div>

          {profileNotice && <div className="success-banner" style={{ marginTop: 8 }}>{profileNotice}</div>}
          {profileError && <div className="error-banner" style={{ marginTop: 8 }}>{profileError}</div>}

          {editingProfile && (
            <form className="profile-form" onSubmit={saveProfile}>
              <label className="field">
                City
                <select value={editCity} onChange={(e) => setEditCity(e.target.value)}>
                  {CITIES.map((c) => (
                    <option key={c} value={c}>{c}</option>
                  ))}
                </select>
              </label>
              <label className="field">
                Address
                <input value={editAddress} onChange={(e) => setEditAddress(e.target.value)} />
              </label>
              <label className="field">
                Diet
                <select value={editDiet} onChange={(e) => setEditDiet(e.target.value)}>
                  {DIETS.map((d) => (
                    <option key={d} value={d}>{d}</option>
                  ))}
                </select>
              </label>
              <label className="field">
                Allergens (comma-separated)
                <input value={editAllergens} onChange={(e) => setEditAllergens(e.target.value)} />
              </label>
              <label className="field">
                Budget (₹)
                <input
                  type="number"
                  min={50}
                  value={editBudget}
                  onChange={(e) => setEditBudget(e.target.value)}
                />
              </label>
              <button className="btn small" type="submit" disabled={profileSaving}>
                {profileSaving ? "Saving..." : "Save Profile"}
              </button>
            </form>
          )}
        </div>

        <div className="card">
          <h3>Live Cart</h3>
          {cart.items?.length ? (
            <>
              <div style={{ fontSize: 12, color: "#94a3b8", marginBottom: 8 }}>{cart.restaurant_name}</div>
              {cart.items.map((it) => (
                <div key={it.dish_id} className="cart-row">
                  <span>{it.quantity}× {it.name}</span>
                  <span>₹{it.line_total}</span>
                </div>
              ))}
              <div className="cart-row" style={{ fontWeight: 700, borderBottom: "none", marginTop: 6 }}>
                <span>Total (ETA {cart.estimated_eta_minutes}m)</span>
                <span>₹{cart.subtotal}</span>
              </div>
            </>
          ) : (
            <div style={{ fontSize: 13, color: "#64748b" }}>Cart is empty</div>
          )}
        </div>

        {activeOrder && (
          <div className="card">
            <h3>Live Order Tracker</h3>
            <div style={{ marginBottom: 8 }}>
              <span className="status-pill">{activeOrder.status}</span>
            </div>
            <div style={{ fontSize: 12, color: "#94a3b8" }}>
              Order ID: {activeOrder.order_id.slice(0, 8)}...<br />
              Total: ₹{activeOrder.total_amount} · ETA: {activeOrder.eta_minutes} mins
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
