"use strict";

(() => {
  const $ = id => document.getElementById(id);
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;

  // `note` is the last reply from the server; `noteId` is null when no note is open.
  let note = null, noteId = null;
  let ear = null, wantEar = false, usedMic = false;
  let talking = null; // what is being said aloud, and whether to listen again after
  let queue = Promise.resolve();
  let opening = null; // the request creating a note, shared by everyone waiting for it
  let discarded = 0; // raised by New note, so a note that arrives late is closed, not shown
  let micRequest = 0, micWaiting = false; // a Start listening still waiting for its note

  // Everything on screen is set as text, never as HTML: it is whatever someone said.
  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  async function post(url, body) {
    const res = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const data = await res.json();
    if (!res.ok) throw Object.assign(new Error(data.error || res.statusText), { status: res.status });
    return data;
  }

  function status(text) { $("agent").textContent = text; }

  // ---- Showing the note ---------------------------------------------------

  function hot(index, on) {
    document.querySelectorAll(`[data-item="${index}"]`).forEach(n => n.classList.toggle("hot", on));
  }

  function linked(node, index) {
    node.dataset.item = index;
    node.onmouseenter = () => hot(index, true);
    node.onmouseleave = () => hot(index, false);
    node.onclick = () => {
      const other = [...document.querySelectorAll(`[data-item="${index}"]`)].find(n => n !== node);
      if (other) other.scrollIntoView({ block: "nearest" });
    };
  }

  // One line of speech with the words behind each understood item marked.
  function heardLine(text, utterance) {
    const spans = [];
    note.items.forEach((item, index) => {
      for (const span of [item, ...item.also]) {
        if (span.utterance === utterance) spans.push([span.start, span.end, index]);
      }
    });
    spans.sort((a, b) => a[0] - b[0]);
    const chars = Array.from(text); // positions count characters, as the server does
    const line = el("p", "line");
    let at = 0;
    for (const [start, end, index] of spans) {
      line.append(chars.slice(at, start).join(""));
      const mark = el("mark", "", chars.slice(start, end).join(""));
      linked(mark, index);
      line.append(mark);
      at = end;
    }
    line.append(chars.slice(at).join(""));
    return line;
  }

  function card(item, index) {
    const box = el("article", "item" + (item.unsure.length ? " doubt" : ""));
    box.append(el("div", "kind", item.kind), el("div", "", item.text));
    const details = [];
    if (item.date) {
      const day = new Date(item.date + "T00:00:00");
      details.push(day.toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", year: "numeric" }));
    }
    if (item.time) details.push(item.time);
    if (item.amount) details.push(item.amount);
    details.push(...item.people.map(person => "who: " + person), ...item.shopping);
    if (item.contact) details.push(item.contact);
    if (details.length) {
      const chips = el("div", "chips");
      chips.append(...details.map(text => el("span", "chip", text)));
      box.append(chips);
    }
    for (const doubt of item.unsure) box.append(el("div", "warn", "Not sure: " + doubt));
    for (const change of item.changes) box.append(el("div", "from", "Changed " + change));
    box.append(el("div", "from", "You said: “" + [item.quote, ...item.also.map(a => a.quote)].join("” then “") + "”"));
    linked(box, index);
    return box;
  }

  function render() {
    const items = note ? note.items : [];
    $("heard").replaceChildren(...(note ? note.heard.map(heardLine) : []));
    if (!$("heard").childElementCount) $("heard").append(el("p", "hint", "Nothing yet. Start listening, or type below."));
    $("heard").scrollTop = $("heard").scrollHeight;
    $("items").replaceChildren(...items.map(card));
    $("count").textContent = items.length ? "· " + items.length : "";
    $("confirm").hidden = !(noteId && note && note.confirming);
    $("save").disabled = !noteId || !items.length;
    $("copy").disabled = $("download").disabled = !items.length;
  }

  async function showSaved() {
    const { notes } = await (await fetch("/api/notes")).json();
    const list = notes.reverse().map(saved => {
      const box = el("details");
      box.append(el("summary", "", "Saved " + new Date(saved.saved_at).toLocaleString()), el("pre", "", saved.markdown));
      return box;
    });
    $("saved").replaceChildren(...(list.length ? list : [el("p", "hint", "None yet. A note is stored only after you say yes.")]));
  }

  // ---- Talking to the server ----------------------------------------------

  // Typing and Start listening can both ask at once; they must get the same note.
  function ensureNote() {
    if (noteId) return Promise.resolve();
    if (opening) return opening;
    const asked = discarded;
    opening = post("/api/notes", {}).then(reply => {
      if (asked !== discarded) {
        post(`/api/notes/${reply.note_id}/say`, { text: "cancel" }).catch(() => {});
        return;
      }
      note = reply;
      noteId = reply.note_id;
      status(reply.text);
      render();
    }).finally(() => { if (asked === discarded) opening = null; });
    return opening;
  }

  // One request at a time and in order, so nothing said while waiting is lost.
  function hear(text) {
    if (!text.trim()) return;
    queue = queue.then(async () => {
      try {
        await ensureNote();
        if (!noteId) return; // New note was pressed while this was waiting
        const reply = await post(`/api/notes/${noteId}/say`, { text });
        note = reply;
        status(reply.text);
        if (reply.ended) {
          noteId = null;
          stopListening();
          await showSaved();
        }
        render();
        // Only a read-back is spoken: talking over the speaker would end up in the note.
        if ((reply.confirming || reply.saved) && usedMic) sayAloud(reply.text);
      } catch (err) {
        status(err.status === 410 ? "That note has expired. Start a new one." : err.message);
        if (err.status === 410) { noteId = null; render(); }
      }
    });
  }

  // ---- Microphone and voice ------------------------------------------------

  // Cancelling fires the old sentence's end handlers, which would restart the
  // microphone, so they are removed first.
  function quiet() {
    if (!talking) return;
    talking.utterance.onend = talking.utterance.onerror = null;
    talking = null;
    speechSynthesis.cancel();
  }

  // Cut the voice short and carry on listening if it was listening before.
  function interrupt() {
    const resume = talking && talking.resume;
    quiet();
    if (resume) startListening();
  }

  // The microphone is off while the agent talks, so it does not hear itself.
  function sayAloud(text) {
    if (!window.speechSynthesis) return;
    const resume = Boolean(noteId) && (wantEar || Boolean(talking && talking.resume));
    quiet();
    if (ear) { wantEar = false; ear.abort(); }
    const utterance = new SpeechSynthesisUtterance(text);
    talking = { utterance, resume };
    utterance.onend = utterance.onerror = () => {
      talking = null;
      if (resume && noteId) startListening(); else if (!wantEar) stopListening();
    };
    if (resume) $("note-mic").textContent = "Stop listening";
    speechSynthesis.speak(utterance);
  }

  function startListening() {
    if (!Recognition) return;
    wantEar = true;
    usedMic = true;
    $("note-mic").textContent = "Stop listening";
    if (ear) return;
    const rec = new Recognition();
    rec.lang = "en-US";
    rec.continuous = true;
    rec.interimResults = true;
    rec.onresult = e => {
      let interim = "";
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const words = e.results[i][0].transcript;
        if (e.results[i].isFinal) hear(words.trim()); else interim += words;
      }
      $("interim").textContent = interim;
    };
    rec.onerror = e => {
      if (e.error !== "no-speech" && e.error !== "aborted") {
        wantEar = false;
        status("Microphone unavailable (" + e.error + "). You can type instead.");
      }
    };
    // The browser stops after a pause; keep going until the speaker says stop.
    rec.onend = () => {
      ear = null;
      $("interim").textContent = "";
      if (wantEar) startListening(); else if (!(talking && talking.resume)) $("note-mic").textContent = "Start listening";
    };
    ear = rec;
    rec.start();
  }

  function stopListening() {
    micRequest++; // calls off a start that has not happened yet
    micWaiting = false;
    wantEar = false;
    if (ear) ear.stop();
    $("note-mic").textContent = "Start listening";
  }

  // ---- Buttons --------------------------------------------------------------

  $("note-mic").onclick = () => {
    const listening = wantEar || micWaiting || Boolean(talking && talking.resume);
    quiet();
    if (listening) return stopListening();
    const request = ++micRequest;
    micWaiting = true;
    $("note-mic").textContent = "Stop listening";
    ensureNote().then(() => {
      if (request !== micRequest) return;
      micWaiting = false;
      if (noteId) startListening(); else stopListening();
    }).catch(err => {
      if (request !== micRequest) return;
      stopListening();
      status(err.message);
    });
  };
  $("note-form").onsubmit = e => {
    e.preventDefault();
    const text = $("note-text").value;
    $("note-text").value = "";
    hear(text);
  };
  $("save").onclick = () => hear("save");
  $("yes").onclick = () => { interrupt(); hear("yes"); };
  $("no").onclick = () => { interrupt(); hear("no"); };
  $("new").onclick = () => {
    stopListening();
    quiet();
    discarded++;
    opening = null;
    queue = queue.then(() => {
      if (noteId) post(`/api/notes/${noteId}/say`, { text: "cancel" }).catch(() => {});
      note = noteId = null;
      usedMic = false;
      status("");
      render();
    });
  };
  $("copy").onclick = () => navigator.clipboard.writeText(note.markdown)
    .then(() => status("Copied."))
    .catch(() => status("The browser did not allow copying. Use Download."));
  $("download").onclick = () => {
    const link = el("a");
    link.href = URL.createObjectURL(new Blob([note.markdown], { type: "text/markdown" }));
    link.download = "note.md";
    link.click();
    URL.revokeObjectURL(link.href);
  };

  if (!Recognition) {
    $("note-hint").textContent = "This browser has no speech recognition. Type instead, or open the page in Chrome or Edge.";
    $("note-mic").disabled = true;
  }
  render();
  showSaved();
})();
