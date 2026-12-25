import { useEffect, useRef, useState } from "react";

const API_BASE = import.meta.env.VITE_API_BASE || "http://localhost:8000";

const QUICK_CHIPS = [
  "Order something spicy under ₹300 in 30 mins",
  "Show me top rated restaurants here",
  "Bhai kuch veg aur light bhej do",
  "Yes, place the order",
];

export default function App() {
  const [token, setToken] = useState(localStorage.getItem("twiggy_token") || "");
  const [profile, setProfile] = useState(null);
  const [diet, setDiet] = useState("veg");
  const [allergens, setAllergens] = useState("peanut");
  const [city, setCity] = useState("Bengaluru");
  const [budget, setBudget] = useState(500);

  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [cart, setCart] = useState({ items: [], subtotal: 0, estimated_eta_minutes: 0 });
  const [activeOrder, setActiveOrder] = useState(null);
  const [listening, setListening] = useState(false);
  const endRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  useEffect(() => {
    if (!token) return;
    fetch(`${API_BASE}/api/profile`, { headers: { Authorization: `Bearer ${token}` } })
      .then((r) => (r.ok ? r.json() : null))
      .then((p) => {
        if (p) setProfile(p);
      });
    fetch(`${API_BASE}/api/cart`, { headers: { Authorization: `Bearer ${token}` } })
      .then((r) => (r.ok ? r.json() : null))
      .then((c) => c && setCart(c));
  }, [token]);

  async function startSession(e) {
    e.preventDefault();
    const res = await fetch(`${API_BASE}/api/eval/token`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        diet,
        allergens: allergens.split(",").map((s) => s.trim()).filter(Boolean),
        city,
        budget: Number(budget),
      }),
    });
    const data = await res.json();
    localStorage.setItem("twiggy_token", data.token);
    setToken(data.token);
    setMessages([]);
    setActiveOrder(null);
  }

  function startOrderTracking(orderId) {
    fetch(`${API_BASE}/api/orders/${orderId}/stream`, {
      headers: { Authorization: `Bearer ${token}` },
    }).then(async (res) => {
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        const text = decoder.decode(value);
        for (const line of text.split("\n")) {
          if (line.startsWith("data:")) {
            const payload = JSON.parse(line.slice(5).trim());
            setActiveOrder(payload);
          }
        }
      }
    });
  }

  async function sendMessage(textOverride) {
    const text = (textOverride ?? input).trim();
    if (!text || loading) return;
    setInput("");
    setLoading(true);

    const userMsg = { role: "user", content: text };
    const historyForApi = [...messages.filter((m) => m.role === "user" || m.role === "assistant"), userMsg].map(
      ({ role, content }) => ({ role, content })
    );

    setMessages((prev) => [...prev, userMsg, { role: "assistant", content: "" }]);

    const res = await fetch(`${API_BASE}/api/chat/stream`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify({ messages: historyForApi }),
    });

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
        const line = part.trim();
        if (!line.startsWith("data:")) continue;
        const ev = JSON.parse(line.slice(5).trim());

        if (ev.type === "token") {
          setMessages((prev) => {
            const next = [...prev];
            const last = next[next.length - 1];
            if (last?.role === "assistant") {
              next[next.length - 1] = { ...last, content: last.content + ev.content };
            }
            return next;
          });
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
          setMessages((prev) => [...prev, { role: "assistant", content: `Error: ${ev.message}` }]);
        }
      }
    }
    setLoading(false);
  }

  function startVoice() {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      alert("Voice input requires Chrome or Edge.");
      return;
    }
    const rec = new SpeechRecognition();
    rec.lang = "en-IN";
    rec.onstart = () => setListening(true);
    rec.onend = () => setListening(false);
    rec.onresult = (e) => {
      const transcript = e.results[0][0].transcript;
      setInput(transcript);
    };
    rec.start();
  }

  if (!token || !profile) {
    return (
      <div style={{ maxWidth: 420, margin: "80px auto", padding: 24 }} className="card">
        <h2 style={{ color: "#f97316", marginTop: 0 }}>Twiggy Genie</h2>
        <p style={{ fontSize: 13, color: "#94a3b8" }}>Create a session profile to start ordering.</p>
        <form onSubmit={startSession} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <label>City
            <select value={city} onChange={(e) => setCity(e.target.value)} style={{ width: "100%", padding: 8 }}>
              {["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"].map((c) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </select>
          </label>
          <label>Diet
            <select value={diet} onChange={(e) => setDiet(e.target.value)} style={{ width: "100%", padding: 8 }}>
              {["veg", "jain", "eggetarian", "nonveg"].map((d) => (
                <option key={d} value={d}>{d}</option>
              ))}
            </select>
          </label>
          <label>Allergens (comma-separated)
            <input value={allergens} onChange={(e) => setAllergens(e.target.value)} style={{ width: "100%", padding: 8 }} />
          </label>
          <label>Default Budget (₹)
            <input type="number" value={budget} onChange={(e) => setBudget(e.target.value)} style={{ width: "100%", padding: 8 }} />
          </label>
          <button className="btn" type="submit">Start Ordering with Genie</button>
        </form>
      </div>
    );
  }

  return (
    <div className="layout">
      <div className="chat-col">
        <div className="header">
          <h1>Twiggy Genie</h1>
          <button
            className="btn secondary"
            onClick={() => {
              localStorage.removeItem("twiggy_token");
              setToken("");
              setProfile(null);
            }}
          >
            Switch Profile
          </button>
        </div>

        <div className="messages">
          {messages.map((m, i) =>
            m.role === "tool" ? (
              <details key={i} className="tool-box">
                <summary>Tool: {m.name}({JSON.stringify(m.args)})</summary>
                <pre>{JSON.stringify(m.result, null, 2)}</pre>
              </details>
            ) : (
              <div key={i} className={`msg ${m.role}`}>
                {m.content || (loading && i === messages.length - 1 ? "Thinking..." : "")}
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

        <div className="input-bar">
          <button className="btn secondary" onClick={startVoice} title="Voice Ordering">
            {listening ? "Listening..." : "Mic"}
          </button>
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && sendMessage()}
            placeholder="Ask Genie to order food (English or Hinglish)..."
          />
          <button className="btn" onClick={() => sendMessage()} disabled={loading}>
            Send
          </button>
        </div>
      </div>

      <div className="side-col">
        <div className="card">
          <h3>Your Profile</h3>
          <div>
            <span className="badge">{profile.city}</span>
            <span className="badge">Diet: {profile.diet}</span>
            <span className="badge">Budget: ₹{profile.budget}</span>
          </div>
          <div style={{ fontSize: 12, color: "#94a3b8", marginTop: 6 }}>
            Allergens: {profile.allergens.length ? profile.allergens.join(", ") : "None"}
          </div>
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
