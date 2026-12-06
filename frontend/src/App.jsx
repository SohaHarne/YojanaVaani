import { useRef, useState } from "react";
import { LANG_TO_LOCALE, UI_STRINGS } from "./data/uiStrings";

const API_BASE = "https://yojanavaani-backend-vvzk.onrender.com";

export default function App() {
  const [screen, setScreen] = useState("language");
  const [lang, setLang] = useState("en");
  const [messages, setMessages] = useState([]);
  const [inputText, setInputText] = useState("");
  const [profile, setProfile] = useState({});
  const [eligibility, setEligibility] = useState({
    eligible: [],
    need_more_info: [],
    not_eligible: [],
    needs_official_verification: [],
  });
  const [checklist, setChecklist] = useState({
    for_all_schemes: [],
    scheme_specific: {},
  });
  const [offices, setOffices] = useState([]);
  const [loading, setLoading] = useState(false);
  const [listening, setListening] = useState(false);
  const [offlineMode, setOfflineMode] = useState(false);
  const recognitionRef = useRef(null);

  const t = UI_STRINGS[lang] || UI_STRINGS.en;

  function speakText(text) {
    if (!("speechSynthesis" in window)) return;
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(text);
    utter.lang = LANG_TO_LOCALE[lang] || "en-IN";
    window.speechSynthesis.speak(utter);
  }

  function startSession(selectedLang, guided = false) {
    setLang(selectedLang);
    setOfflineMode(guided);
    setProfile({});
    setEligibility({ eligible: [], need_more_info: [], not_eligible: [] });
    setChecklist({ for_all_schemes: [], scheme_specific: {} });
    setOffices([]);

    const greeting =
      selectedLang === "mr"
        ? "नमस्कार! मी योजनावाणी आहे. तुमचे वय, व्यवसाय, उत्पन्न किंवा जमिनीबद्दल थोडक्यात सांगा."
        : selectedLang === "hi"
          ? "नमस्ते! मैं योजनावाणी हूँ। अपनी उम्र, काम, आय या ज़मीन के बारे में थोड़ा बताएं।"
          : "Hello! I am YojanaVaani. Tell me a little about your age, occupation, income, or land.";

    setMessages([{ role: "assistant", text: greeting }]);
    setScreen(guided ? "results" : "chat");
  }

 
async function sendMessage(textToSend) {
  const trimmed = (textToSend ?? inputText).trim();
  if (!trimmed || loading) return;

  // Capture existing conversation before adding the new message.
  const history = messages.map((item) => ({
    role: item.role,
    content: item.text,
  }));

  setInputText("");
  setMessages((prev) => [...prev, { role: "user", text: trimmed }]);
  setLoading(true);

  try {
    const res = await fetch(`${API_BASE}/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message: trimmed,
        language: lang,
        profile,
        history,
      }),
    });

    if (!res.ok) throw new Error("Chat request failed");
    const data = await res.json();

    setProfile(data.profile || {});
    setEligibility(
      data.eligibility || {
        eligible: [],
        need_more_info: [],
        not_eligible: [],
         needs_official_verification: [],
      }
    );
    setChecklist(
      data.checklist || {
        for_all_schemes: [],
        scheme_specific: {},
      }
    );
    setMessages((prev) => [
      ...prev,
      { role: "assistant", text: data.reply },
    ]);
  } catch (err) {
    setMessages((prev) => [
      ...prev,
      {
        role: "assistant",
        text: `Debug error: ${err?.message || "Failed to reach /chat"}. Check backend terminal and GEMINI_API_KEY.`,
      },
    ]);
  } finally {
    setLoading(false);
  }
}

  async function evaluateGuidedProfile(nextProfile) {
    setProfile(nextProfile);
    try {
      const res = await fetch(`${API_BASE}/eligibility`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ profile: nextProfile }),
      });
      const evalData = await res.json();
      setEligibility(evalData);

      const ids = (evalData.eligible || []).map((s) => s.id).join(",");
      const chkRes = await fetch(
        `${API_BASE}/checklist?scheme_ids=${encodeURIComponent(ids)}`
      );
      const chkData = await chkRes.json();
      setChecklist(chkData);
    } catch {
      // Keep current state if backend is unreachable
    }
  }

  function toggleVoiceInput() {
    const SpeechRecognition =
      window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      alert("Speech recognition is not supported in this browser. Please type instead.");
      return;
    }

    if (listening && recognitionRef.current) {
      recognitionRef.current.stop();
      setListening(false);
      return;
    }

    const recognition = new SpeechRecognition();
    recognition.lang = LANG_TO_LOCALE[lang] || "en-IN";
    recognition.interimResults = false;
    recognition.onresult = (event) => {
      const transcript = event.results[0][0].transcript;
      setListening(false);
      sendMessage(transcript);
    };
    recognition.onerror = () => setListening(false);
    recognition.onend = () => setListening(false);

    recognitionRef.current = recognition;
    setListening(true);
    recognition.start();
  }


function fetchNearestOffices() {
  if (!navigator.geolocation) {
    alert("Location is not supported by your browser. Please use a supported browser.");
    return;
  }

  navigator.geolocation.getCurrentPosition(
    async (pos) => {
      try {
        const { latitude, longitude } = pos.coords;

        const res = await fetch(
          `${API_BASE}/offices?lat=${latitude}&lng=${longitude}&limit=3`
        );

        if (!res.ok) {
          throw new Error("Unable to retrieve nearby offices.");
        }

        const data = await res.json();
        const nearbyOffices = data.offices || [];

        setOffices(nearbyOffices);

        if (nearbyOffices.length === 0) {
          alert("No nearby offices found. Please try again from another location.");
        }
      } catch (err) {
        alert(
          err.message || "Unable to connect to the office service. Please try again."
        );
      }
    },
    (error) => {
      if (error.code === 1) {
        alert("Location permission denied. Please allow location access in your browser settings.");
      } else if (error.code === 2) {
        alert("Your location is currently unavailable. Please try again.");
      } else if (error.code === 3) {
        alert("Location request timed out. Please try again.");
      } else {
        alert("Unable to detect your location.");
      }
    },
    {
      enableHighAccuracy: true,
      timeout: 10000,
      maximumAge: 60000,
    }
  );
}

  return (
    <div className="container">
      <header className="header">
        <div>
          <h1>{t.appName}</h1>
          <p className="subtitle">{t.tagline}</p>
        </div>
        {screen !== "language" && (
          <div className="nav-group">
            <button onClick={() => setScreen("chat")} className="btn">
              Chat
            </button>
            <button onClick={() => setScreen("results")} className="btn btn-green">
              {t.viewResults} ({eligibility.eligible.length})
            </button>
            <button onClick={() => setScreen("language")} className="btn">
              {t.startOver}
            </button>
          </div>
        )}
      </header>

      {screen === "language" && (
        <section className="card">
          <h2>{t.pickLanguage}</h2>
          <div className="lang-grid">
            <button onClick={() => startSession("en", false)} className="lang-btn">
              English
            </button>
            <button onClick={() => startSession("hi", false)} className="lang-btn">
              हिन्दी (Hindi)
            </button>
            <button onClick={() => startSession("mr", false)} className="lang-btn">
              मराठी (Marathi)
            </button>
          </div>

          <div className="nav-group" style={{ marginTop: "16px", flexWrap: "wrap" }}>
            <button onClick={() => startSession("mr", true)} className="btn btn-amber">
              {t.offlineGuided} (मराठी)
            </button>
            <button onClick={() => startSession("en", true)} className="btn btn-amber">
              {t.offlineGuided} (English)
            </button>
          </div>
        </section>
      )}

      {screen === "chat" && (
        <section>
          <div className="chat-box">
            {messages.map((m, idx) => (
              <div
                key={idx}
                className={`bubble ${
                  m.role === "user" ? "bubble-user" : "bubble-bot"
                }`}
              >
                <p>{m.text}</p>
                {m.role === "assistant" && (
                  <button
                    onClick={() => speakText(m.text)}
                    className="listen-btn"
                  >
                    {t.listenReply}
                  </button>
                )}
              </div>
            ))}
            {loading && <p className="subtitle">Thinking...</p>}
          </div>

          <div className="input-row">
            <button
              onClick={toggleVoiceInput}
              className={`btn ${listening ? "btn-red" : "btn-blue"}`}
            >
              {listening ? t.micStop : t.micStart}
            </button>
            <input
              value={inputText}
              onChange={(e) => setInputText(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && sendMessage()}
              placeholder={t.placeholder}
              className="text-input"
            />
            <button onClick={() => sendMessage()} className="btn btn-primary">
              {t.send}
            </button>
          </div>
        </section>
      )}

      {screen === "results" && (
        <section>
        
{offlineMode && (
  <div className="card">
    <h2>{t.offlineGuided}</h2>

    <div className="form-grid">
      {/* Occupation */}
      <select
        value={profile.occupation || ""}
        onChange={(e) =>
          evaluateGuidedProfile({
            ...profile,
            occupation: e.target.value || undefined,
          })
        }
      >
        <option value="">Select Occupation</option>
        <option value="farmer">Farmer</option>
        <option value="agricultural_labourer">Agricultural Labourer</option>
        <option value="student">Student</option>
        <option value="street_vendor">Street Vendor</option>
        <option value="daily_wage_worker">Daily Wage Worker</option>
        <option value="self_employed">Self-Employed</option>
        <option value="salaried_employee">Salaried Employee</option>
        <option value="unemployed">Unemployed</option>
        <option value="homemaker">Homemaker</option>
        <option value="other">Other</option>
      </select>

      {/* Age */}
      <input
        type="number"
        min="0"
        max="120"
        placeholder="Age (years)"
        value={profile.age ?? ""}
        onChange={(e) =>
          evaluateGuidedProfile({
            ...profile,
            age: e.target.value === "" ? undefined : Number(e.target.value),
          })
        }
      />

      {/* Land */}
      <input
        type="number"
        min="0"
        step="0.1"
        placeholder="Land (acres)"
        value={profile.land_acres ?? ""}
        onChange={(e) =>
          evaluateGuidedProfile({
            ...profile,
            land_acres:
              e.target.value === "" ? undefined : Number(e.target.value),
          })
        }
      />

      {/* Annual Income */}
      <input
        type="number"
        min="0"
        placeholder="Annual Income (INR)"
        value={profile.annual_income ?? ""}
        onChange={(e) =>
          evaluateGuidedProfile({
            ...profile,
            annual_income:
              e.target.value === "" ? undefined : Number(e.target.value),
          })
        }
      />

      {/* Government Employee */}
      <select
        value={
          profile.is_govt_employee === true
            ? "yes"
            : profile.is_govt_employee === false
              ? "no"
              : ""
        }
        onChange={(e) =>
          evaluateGuidedProfile({
            ...profile,
            is_govt_employee:
              e.target.value === ""
                ? undefined
                : e.target.value === "yes",
          })
        }
      >
        <option value="">Government Employee?</option>
        <option value="yes">Yes</option>
        <option value="no">No</option>
      </select>
    </div>
  </div>
)}

<div className="card">
  <h2>Needs Official Verification</h2>
  <p className="subtitle">
    These schemes need confirmation from official government
    sources before their eligibility can be relied upon.
  </p>

  {(eligibility.needs_official_verification || []).length === 0 ? (
    <p className="subtitle">
      No schemes currently require additional verification.
    </p>
  ) : (
    eligibility.needs_official_verification.map((scheme) => (
      <div
        key={scheme.id}
        style={{
          borderTop: "1px solid #e2e8f0",
          paddingTop: "12px",
          marginTop: "12px",
        }}
      >
        <h3>{scheme.name?.[lang] || scheme.name?.en || scheme.id}</h3>

        <p style={{ color: "#b45309", fontWeight: 600 }}>
          Official verification required
        </p>

        {scheme.benefit && (
          <p>
            {scheme.benefit?.[lang] || scheme.benefit?.en}
          </p>
        )}

        {scheme.official_url && (
          <a
            href={scheme.official_url}
            target="_blank"
            rel="noreferrer"
          >
            Visit official website
          </a>
        )}
      </div>
    ))
  )}
</div>

    
  
    

          <div className="card">
            <h2>{t.eligibleTitle}</h2>
            {eligibility.eligible.length === 0 ? (
              <p className="subtitle" style={{ marginTop: "8px" }}>
                No fully matched schemes yet. Answer more questions in Chat or adjust filters.
              </p>
            ) : (
              eligibility.eligible.map((scheme) => (
                <div
                  key={scheme.id}
                  style={{ borderTop: "1px solid #e2e8f0", paddingTop: "12px", marginTop: "12px" }}
                >
                  <h3>{scheme.name?.[lang] || scheme.name?.en}</h3>
                  <p style={{ color: "#047857", fontWeight: 600 }}>
                    {scheme.benefit?.[lang] || scheme.benefit?.en}
                  </p>
                  <ul className="list">
                    {(scheme.matched_reasons || []).map((r, i) => (
                      <li key={i}>{r}</li>
                    ))}
                  </ul>
                  {scheme.official_url && (
                    <a href={scheme.official_url} target="_blank" rel="noreferrer">
                      {scheme.official_url}
                    </a>
                  )}
                </div>
              ))
            )}
          </div>

          <div className="card">
            <div className="section-header">
              <h2>{t.checklistTitle}</h2>
              <button onClick={() => window.print()} className="btn btn-primary">
                {t.printChecklist}
              </button>
            </div>
            <div>
              <strong>{t.allSchemesDocs}</strong>
              <ul className="list">
                {(checklist.for_all_schemes || []).map((doc) => (
                  <li key={doc}>{doc}</li>
                ))}
              </ul>
            </div>
            <div>
              <strong>{t.specificDocs}</strong>
              <ul className="list">
                {Object.entries(checklist.scheme_specific || {}).map(([sid, docs]) =>
                  docs.length ? (
                    <li key={sid}>
                      <strong>{sid}:</strong> {docs.join(", ")}
                    </li>
                  ) : null
                )}
              </ul>
            </div>
          </div>

          <div className="card">
            <div className="section-header">
              <h2>{t.officesTitle}</h2>
              <button onClick={fetchNearestOffices} className="btn btn-blue">
                {t.useLocation}
              </button>
            </div>
            
{offices.map((off) => (
  <div key={off.id} className="office-row">
    <div>
      <strong>{off.name?.[lang] || off.name?.en}</strong>

      <p className="subtitle">{off.address}</p>

      {off.timings && (
        <p className="subtitle">
          <strong>Opening Hours:</strong> {off.timings}
        </p>
      )}

      {off.services?.length > 0 && (
        <div style={{ marginTop: "6px" }}>
          <strong>Available Services:</strong>
          <ul className="list">
            {off.services.map((service) => (
              <li key={service} style={{ textTransform: "capitalize" }}>
                {service.replace(/_/g, " ")}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>

    <div style={{ textAlign: "right" }}>
      <p>
        <strong>
          {Number(off.distance_km).toFixed(2)} {t.kmAway}
        </strong>
      </p>

      <a
        href={`https://www.google.com/maps/search/?api=1&query=${off.lat},${off.lng}`}
        target="_blank"
        rel="noreferrer"
      >
        {t.getDirections}
      </a>
    </div>
  </div>
))}

          </div>

          <p className="disclaimer">{t.disclaimer}</p>
        </section>
      )}
    </div>
  );
}