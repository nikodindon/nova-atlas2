"use strict";
const $ = (q) => document.querySelector(q),
  $$ = (q) => [...document.querySelectorAll(q)];
const esc = (v) =>
  String(v ?? "").replace(
    /[&<>"']/g,
    (x) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        x
      ],
  );
const cap = (v) =>
  esc(
    {
      geopolitique: "Géopolitique",
      economie: "Économie",
      regions: "Régions",
      sante: "Santé",
      societe: "Société",
      amerique_latine: "Amérique latine",
    }[v] || v.replaceAll("_", " "),
  ).replace(/^./, (x) => x.toUpperCase());
const date = (t, long = false) =>
  t
    ? new Date(t * 1000).toLocaleString("fr-FR", {
        ...(long ? { day: "numeric", month: "short" } : {}),
        hour: "2-digit",
        minute: "2-digit",
      })
    : "—";
const label = {
  home: "À la une",
  live: "En direct",
  saved: "Mes favoris",
  admin: "Administration",
  editions: "Les éditions",
};
let view = "home",
  tab = "pilot",
  page = 0,
  q = "",
  cats = [],
  feedQuery = "",
  news = {},
  admin = {},
  editions = [],
  serial = 0,
  timer;
let audio = $("#audio"),
  speaking = false,
  queue = [],
  stream = "",
  utterance;
document.body.classList.toggle("dark", localStorage.theme === "dark");
function toast(t) {
  clearTimeout(timer);
  $("#toast").textContent = t;
  $("#toast").hidden = false;
  timer = setTimeout(() => ($("#toast").hidden = true), 5500);
}
async function api(url, data) {
  const r = await fetch(
    "/api/" + url,
    data
      ? {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-CSRF-Token": $("meta[name=csrf]").content,
          },
          body: JSON.stringify(data),
        }
      : {},
  );
  if (r.status === 401) {
    location.href = "/login";
    throw Error("Session expirée");
  }
  const obj = await r.json().catch(() => ({}));
  if (!r.ok)
    throw Error(
      obj.error ||
        "Opération impossible. Vérifiez les champs et votre connexion.",
    );
  return obj;
}
const btn = (a, t, id = "", cls = "") =>
  `<button type="button" class="${cls}" data-act="${a}" data-id="${id}">${t}</button>`;
function dialog(t) {
  $("#detail").innerHTML = t;
  $("#modal").showModal();
  $("#modal").scrollTop = 0;
}
function navigate(next) {
  view = next;
  page = 0;
  cats = [];
  q = "";
  feedQuery = "";
  window.scrollTo(0, 0);
  $$("[data-view]").forEach((b) =>
    b.classList.toggle("on", b.dataset.view === view),
  );
  const reading = ["home", "live", "saved"].includes(view);
  $("#bar").innerHTML =
    `<section class="heading"><div><div class="label">${new Date().toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long", year: "numeric" })}</div><h1>${label[view]}</h1></div>
 ${reading ? '<input type="search" id="search" placeholder="Rechercher un sujet, une source…" aria-label="Rechercher">' : view === "admin" ? btn("logout", "Déconnexion") : btn("edition", "+ Édition spéciale")}</section><div id="filters"></div>`;
  let wait;
  if (reading)
    $("#search").oninput = (e) => {
      q = e.target.value;
      page = 0;
      clearTimeout(wait);
      wait = setTimeout(load, 220);
    };
  $("#content").innerHTML = "";
  load();
}
async function load(auto = false) {
  const n = ++serial;
  try {
    if (view === "admin") {
      const a = await api("admin");
      if (n !== serial) return;
      admin = a;
      renderAdmin();
      return;
    }
    if (view === "editions") {
      const a = await api("editions");
      if (n !== serial) return;
      editions = a;
      renderEditions();
      return;
    }
    const params = new URLSearchParams({ mode: view, q, page });
    cats.forEach((c) => params.append("cat", c));
    const a = await api("news?" + params);
    if (n !== serial || (auto && ($("#modal").open || window.scrollY > 100)))
      return;
    news = a;
    renderNews();
  } catch (e) {
    toast(e.message);
  }
}
const meta = (i) =>
  `<div class="meta">${i.score >= news.threshold ? "<b>● FLASH</b> " : ""}<strong>${cap(i.category)}</strong> · ${esc(i.source)} · ${date(i.published, Date.now() / 1000 - i.published > 86400)}</div>`;
const photo = (i) =>
  i.photo
    ? `<img alt="" src="/image/${i.id}" loading="lazy">`
    : '<div class="atlas"><i></i><small>NOVA / ATLAS</small></div>';
const title = (i) => esc(i.headline || i.title);
function card(i, lead = false) {
  return `<article class="${lead ? "lead" : "card"}"><button class="article" data-act="read" data-id="${i.id}">${lead || i.photo ? photo(i) : ""}<div class="copy">${meta(i)}<h2>${title(i)}</h2><p>${esc(i.summary || i.body)}</p><span class="byline">${i.summary ? "Synthèse IA" : "Dépêche"} &nbsp; ↗</span></div></button><button class="star" data-act="save" data-id="${i.id}" aria-label="${i.saved ? "Retirer des favoris" : "Ajouter aux favoris"}">${i.saved ? "★" : "☆"}</button></article>`;
}
function renderNews() {
  $("#filters").innerHTML =
    `<div class="row filters">${btn("all", "Tout", "", cats.length ? "" : "active")}${news.categories.map((c, k) => btn("cat", cap(c), k, cats.includes(c) ? "active" : "")).join("")}</div>
 <div class="status"><span>●</span> ${news.paused ? "Collecte en pause" : news.active + " flux actifs"} · Dernière vérification à ${date(news.last)} ${btn("refresh", "↻ Actualiser")}</div>`;
  const items = news.items;
  let html = "";
  if (!items.length)
    html = `<section class="empty"><h2>${q || cats.length ? "Aucun résultat" : view === "saved" ? "Votre sélection est vide" : "Le fil se prépare"}</h2><p>${view === "saved" ? "Utilisez l’étoile pour garder une dépêche." : "Consultez les flux actifs et leur état dans les réglages."}</p>${btn("sources", "Gérer les sources")}</section>`;
  else if (view === "home" && !page && !q) {
    const [lead, ...rest] = items;
    const latest = news.latest.filter((i) => i.id !== lead.id).slice(0, 5);
    const tail = rest.filter((i) => !latest.some((j) => j.id === i.id));
    html = `<section class="hero">${card(lead, true)}<aside><h3><span>●</span> Les derniers titres</h3>${latest.map((i) => btn("read", `<time>${date(i.published)}</time><strong>${title(i)}</strong>`, i.id, "wire")).join("")}${btn("live", "Tout le direct →", "", "link")}</aside></section>${tail.length ? '<h3 class="rule">La suite de l’actualité</h3><section class="grid">' + tail.map((i) => card(i)).join("") + "</section>" : ""}`;
  } else
    html =
      '<section class="list">' +
      items.map((i) => card(i)).join("") +
      "</section>";
  $("#content").innerHTML =
    html +
    '<div class="pager">' +
    (page ? btn("prev", "← Précédent") : "") +
    (news.more ? btn("next", "Suivant →") : "") +
    "</div>";
}
function read(i) {
  const words = (t) => new Set(t.toLowerCase().match(/[\p{L}0-9]{5,}/gu) || []);
  const tokens = words(i.title);
  const related = news.items
    .filter(
      (j) =>
        j.source !== i.source &&
        [...words(j.title)].filter((w) => tokens.has(w)).length >= 3,
    )
    .slice(0, 3);
  dialog(`${meta(i)}<h2>${title(i)}</h2>${i.photo ? photo(i) + "<small>Image · " + esc(i.source) + "</small>" : ""}
 ${i.summary ? "<p>" + esc(i.summary) + "</p><small>Synthèse IA · " + esc(i.model) + " · à vérifier à la source</small><hr><h3>" + esc(i.title) + "</h3>" : ""}
 <p>${esc(i.body)}</p><div class="row"><a class="primary" href="${esc(i.url)}" target="_blank" rel="noopener noreferrer">Lire la source ↗</a>${btn("save", i.saved ? "★ Retirer" : "☆ Garder", i.id)}${btn("listen", "Écouter", i.id)}${btn("copy", "Copier le résumé", i.id)}</div>
 ${related.length ? "<h3>À rapprocher</h3>" + related.map((j) => btn("read", esc(j.source) + " · " + title(j), j.id, "wire")).join("") : ""}`);
}
function renderEditions() {
  $("#content").innerHTML =
    editions
      .map(
        (d, k) =>
          `<details ${k ? "" : "open"}><summary>${esc(d.name)} · ${date(d.at, true)}</summary>${btn("listenEdition", "▶ Écouter cette édition", k)}${d.items.map((i) => `<h2>${title(i)}</h2><p>${esc(i.summary || i.body)}</p><a target="_blank" rel="noreferrer" href="${esc(i.url)}">${esc(i.source)} ↗</a> ${i.model ? " · IA " + esc(i.model) : ""}`).join("")}</details>`,
      )
      .join("") ||
    "<p>La première édition apparaîtra dès que des articles seront disponibles au créneau prévu.</p>";
}
function field(name, text, v = "", type = "text", extra = "") {
  return `<label>${text}<input name="${name}" type="${type}" value="${esc(v)}" ${extra}></label>`;
}
function check(name, text, v) {
  return `<label class="check"><input type="checkbox" name="${name}" ${v ? "checked" : ""}>${text}</label>`;
}
const sub = {
  pilot: "Vue générale",
  sources: "Sources",
  ai: "Intelligence artificielle",
  schedule: "Publication",
  desk: "Articles",
  account: "Accès",
};
function renderAdmin() {
  $("#filters").innerHTML =
    '<div class="row filters">' +
    Object.keys(sub)
      .map((k) => btn("tab", sub[k], k, k === tab ? "active" : ""))
      .join("") +
    "</div>";
  const a = admin,
    c = a.settings,
    f = a.feeds.filter((x) => x.active),
    input = (k, t, ty = "text") => field(k, t, c[k], ty, "required");
  const metric = (v, t) => `<div><h2>${v}</h2>${t}</div>`;
  const stats =
    metric(a.total.n, "Articles") +
    metric(a.total.pics || 0, "Illustrations") +
    metric(f.length, "Flux actifs") +
    metric(f.filter((x) => x.fail).length, "Flux en erreur") +
    metric(a.queue.n, "Sans synthèse · 24 h") +
    metric(a.queue.failed || 0, "En échec · 24 h") +
    metric((a.calls.ok || 0) + " / " + a.calls.n, "Réussites / appels · 1 h") +
    metric((a.calls.latency || 0) + " s", "Durée moyenne · 1 h");
  let h = "";
  if (tab === "pilot")
    h = `<div class="metrics">${stats}</div><section class="panel"><h3>${c.paused ? "Collecte en pause" : "Collecte continue"} · ${a.cadence} s par flux</h3><p>${c.provider === "off" ? "IA désactivée" : esc(c.provider + " / " + c[c.provider + "_model"]) + " · " + c.hourly + " appels/h au maximum"}</p><div class="row">${btn("poll", "Relever tous les flux")}${btn("edition", "Créer une édition")}${btn("refresh", "Actualiser")}</div></section><h3>Journal d’activité</h3>${a.logs.map((l) => `<div class="line"><time>${date(l.at, true)}</time><b>${esc(l.area)}</b>${esc(l.msg)}</div>`).join("") || "Aucune activité enregistrée."}`;
  if (tab === "sources")
    h = `<div class="row"><input type="search" value="${esc(feedQuery)}" id="find" placeholder="Filtrer les ${a.feeds.length} flux">${btn("edit", "+ Ajouter un flux", "", "primary")}${btn("refresh", "Actualiser")}</div><div id="sources"></div>`;
  if (tab === "ai")
    h = `<form id="settings"><section class="panel"><h3>Choix du moteur</h3><label>Service utilisé<select name="provider">${Object.entries(
      {
        off: "Dépêches sans IA",
        local: "Local · llama.cpp / Ollama",
        proxy: "LiteLLM · réseau privé",
        openai: "OpenAI · forfait ChatGPT",
      },
    )
      .map(
        ([v, t]) =>
          `<option value="${v}" ${v === c.provider ? "selected" : ""}>${t}</option>`,
      )
      .join(
        "",
      )}</select></label><p>Le titre et l’extrait sont envoyés au seul service sélectionné. Les appels ChatGPT consomment le quota du forfait.</p>
 ${["local", "proxy"].map((p) => `<details ${c.provider === p ? "open" : ""}><summary>${p === "local" ? "Serveur local" : "LiteLLM"}</summary>${input(p + "_url", "Adresse de base avec /v1")}${input(p + "_model", "Modèle ou alias")}${field(p + "_key", a.keys[p] ? "Clé enregistrée · vide pour conserver" : "Clé facultative", "", "password", 'autocomplete="new-password"')}${check(p + "_forget", "Supprimer la clé", false)}<small>Changer d’adresse efface la clé précédente.</small></details>`).join("")}
 <details ${c.provider === "openai" ? "open" : ""}><summary>OpenAI · ${a.oauth ? "Connecté" : "Non connecté"}</summary>${input("openai_model", "Modèle ChatGPT")}<p>Ouvrez ce journal via http://127.0.0.1:8787 pour la connexion. Enregistrez vos choix avant de quitter cette page.</p>${btn(a.oauth ? "disconnect" : "oauth", a.oauth ? "Déconnecter" : "Se connecter avec ChatGPT")}</details></section>
 <section class="panel"><h3>Capacité de rédaction</h3><div class="row">${btn("slow", "Petit GPU")}${btn("fast", "Serveur rapide")}</div><div class="fields">${input("hourly", "Appels / heure · 1 à 600", "number")}${input("duty", "Occupation cible (%) · 5 à 100", "number")}${input("timeout", "Délai réseau (s) · 10 à 900", "number")}</div><p>Une seule synthèse à la fois. À 50 %, après 40 s de génération le moteur attend au moins 40 s.</p></section><button class="primary">Enregistrer</button> ${btn("test", "Tester le moteur enregistré")}</form>`;
  if (tab === "schedule")
    h = `<form id="settings"><section class="panel"><h3>Collecte et conservation</h3>${check("paused", "Suspendre la relève RSS", c.paused)}${check("adaptive", "Ralentir les flux si la file IA dépasse une heure de travail (jusqu’à 3 × l’intervalle)", c.adaptive)}<div class="fields">${input("interval", "Secondes par flux · 60 à 3 600", "number")}${input("days", "Jours hors favoris · 1 à 365", "number")}</div><h3>Actualité prioritaire</h3>${check("images", "Récupérer automatiquement les illustrations", c.images)}${input("threshold", "Seuil flash · 50 à 100", "number")}${input("keywords", "Expressions prioritaires, séparées par une virgule")}<h3>Éditions et radio</h3>${input("hours", "Heures locales · la dernière génère le bilan")}${input("zone", "Fuseau horaire")}${field("stream", "Adresse de lecture Icecast · vide pour la lecture vocale", c.stream, "url")}
 <h3>Antenne autonome</h3><p>${esc(a.radio)}</p>${check("broadcast", "Diffuser vers la sortie ATLAS_ICECAST du serveur", c.broadcast)}
 ${input("bulletin_count", "Nombre de sujets · 1 à 10", "number")}${input("bulletin_minutes", "Minutes entre les bulletins · 5 à 180", "number")}<small>Lecture de la musique locale entre les journaux. Le bulletin démarre après la piste en cours.</small></section><button class="primary">Enregistrer</button></form>`;
  if (tab === "desk")
    h =
      "<p>100 dernières entrées · relancer efface la synthèse et replace les articles de moins de 24 h en file.</p>" +
      a.stories
        .map(
          (i) =>
            `<div class="line"><strong>${esc(i.title)}</strong><small>${i.score}/100 · ${i.summary ? "IA" : i.tries + " essai(s)"}</small>${btn("flash", i.score === 100 ? "Déclasser" : "À la une", i.id)}${btn("retry", "Relancer", i.id)}${btn("hide", i.hidden ? "Afficher" : "Masquer", i.id)}</div>`,
        )
        .join("");
  if (tab === "account")
    h = `<form class="panel" id="password"><h3>Changer le mot de passe</h3>${field("current", "Mot de passe actuel", "", "password", "required")}${field("password", "Nouveau mot de passe · 12 caractères minimum", "", "password", "minlength=12 required")}<button class="primary">Modifier et déconnecter les sessions</button></form>`;
  $("#content").innerHTML = h;
  if (tab === "sources") {
    renderSources();
    $("#find").oninput = (e) => {
      feedQuery = e.target.value;
      renderSources();
    };
  }
}
function renderSources() {
  $("#sources").innerHTML = admin.feeds
    .filter((f) =>
      (f.name + f.url + f.category)
        .toLowerCase()
        .includes(feedQuery.toLowerCase()),
    )
    .map(
      (f) =>
        `<div class="line"><div><strong>${esc(f.name)}</strong> · ${cap(f.category)}<small>${esc(f.url)}</small><small>${f.active ? "Dernier passage " + date(f.last) + " · prochain " + date(f.due) + " · " + f.total + " articles" : "En pause"} ${esc(f.error)}</small></div>${btn("toggle", f.active ? "Suspendre" : "Activer", f.id)}${f.active ? btn("poll", "Relever", f.id) : ""}${btn("edit", "Modifier", f.id)}${btn("remove", "Supprimer", f.id)}</div>`,
    )
    .join("");
}
function edit(f = { active: true }) {
  dialog(
    `<h2>Flux RSS ou Atom</h2><form id="feed" data-id="${f.id || ""}">${field("name", "Éditeur", f.name, "text", "required")}${field("category", "Rubrique", f.category, "text", "required")}${field("url", "Adresse du flux", f.url, "url", "required")}${check("active", "Collecte active", f.active)}<button class="primary">Enregistrer</button></form>`,
  );
}
function stop() {
  queue = [];
  speaking = false;
  window.speechSynthesis?.cancel();
  audio.pause();
  audio.removeAttribute("src");
  stream = "";
  $("#track").textContent = "Écouter les derniers titres";
  $("#play").textContent = "▶";
}
function speak(items) {
  stop();
  if (!window.speechSynthesis)
    return toast("Synthèse vocale indisponible sur ce navigateur.");
  queue = items.flatMap((i) => [
    i.headline || i.title,
    ...((i.summary || i.body || "").match(/.{1,190}(?:\s|$)|.{1,190}/g) || []),
  ]);
  speaking = true;
  function next() {
    if (!speaking) return;
    if (!queue.length) return stop();
    let text = queue.shift();
    $("#track").textContent = text;
    const u = new SpeechSynthesisUtterance(text);
    utterance = u;
    u.lang = "fr-FR";
    u.voice =
      speechSynthesis.getVoices().find((v) => v.name === localStorage.voice) ||
      null;
    u.onend = () => {
      if (u === utterance) next();
    };
    u.onerror = () => {
      if (u === utterance && speaking) {
        stop();
        toast("Voix indisponible. Vérifiez le moteur vocal du navigateur.");
      }
    };
    speechSynthesis.speak(u);
    $("#play").textContent = "Ⅱ";
  }
  next();
}
async function play() {
  if (speaking) {
    const p = speechSynthesis.paused;
    if (p) speechSynthesis.resume();
    else speechSynthesis.pause();
    $("#play").textContent = p ? "Ⅱ" : "▶";
    return;
  }
  if (stream && !audio.paused) {
    audio.pause();
    $("#play").textContent = "▶";
    return;
  }
  const a = await api("news?mode=home");
  if (a.stream) {
    stream = a.stream;
    audio.src = stream;
    await audio.play();
    $("#track").textContent = "Radio en direct";
    $("#play").textContent = "Ⅱ";
  } else if (a.items.length) speak(a.items.slice(0, 5));
  else toast("Aucun article à lire.");
}
audio.onended = stop;
document.addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = e.target;
  let d = Object.fromEntries(new FormData(f));
  f.querySelectorAll("[type=checkbox]").forEach((x) => (d[x.name] = x.checked));
  if (f.id === "settings") d = { ...admin.settings, ...d };
  if (f.id === "feed") d.id = Number(f.dataset.id);
  try {
    await api(f.id, d);
    if (f.id === "password") {
      location.href = "/login";
      return;
    }
    $("#modal").close();
    toast("Modifications enregistrées");
    load();
  } catch (err) {
    if ($("#modal").open) {
      let m =
        f.querySelector("p") || f.appendChild(document.createElement("p"));
      m.textContent = err.message;
    } else toast(err.message);
  }
});
document.addEventListener("click", async (e) => {
  const b = e.target.closest("button");
  if (!b) return;
  if (b.dataset.view) return navigate(b.dataset.view);
  const a = b.dataset.act,
    id = Number(b.dataset.id),
    item =
      news.items?.find((i) => i.id === id) ||
      news.latest?.find((i) => i.id === id);
  if (!a) return;
  try {
    switch (a) {
      case "theme":
        localStorage.theme = document.body.classList.toggle("dark")
          ? "dark"
          : "light";
        return;
      case "tab":
        tab = b.dataset.id;
        renderAdmin();
        return;
      case "sources":
        tab = "sources";
        return navigate("admin");
      case "live":
        return navigate("live");
      case "edit":
        return edit(admin.feeds.find((f) => f.id === id));
      case "read":
        return read(item);
      case "close":
        return $("#modal").close();
      case "copy":
        await navigator.clipboard.writeText(
          [
            item.headline || item.title,
            item.summary || item.body,
            item.url,
          ].join("\n"),
        );
        b.textContent = "Copié";
        return;
      case "listen":
        speak([item]);
        $("#modal").close();
        return;
      case "listenEdition":
        return speak(editions[id].items);
      case "play":
        return await play();
      case "stop":
        return stop();
      case "voices": {
        const voices = window.speechSynthesis?.getVoices() || [];
        dialog(
          '<h2>Voix du journal</h2><p>Voix proposées par votre navigateur. Certaines utilisent un service distant.</p><select id="speaker"><option value="">Français par défaut</option>' +
            voices
              .map(
                (v) =>
                  `<option ${v.name === localStorage.voice ? "selected" : ""} value="${esc(v.name)}">${esc(v.name)} · ${esc(v.lang)}</option>`,
              )
              .join("") +
            "</select>",
        );
        $("#speaker").onchange = (e) => (localStorage.voice = e.target.value);
        return;
      }
      case "slow":
      case "fast": {
        const f = $("#settings");
        f.hourly.value = a === "slow" ? 8 : 90;
        f.duty.value = a === "slow" ? 50 : 85;
        f.timeout.value = a === "slow" ? 300 : 90;
        return;
      }
      case "refresh":
        return load();
      case "all":
        cats = [];
        page = 0;
        return load();
      case "cat": {
        const c = news.categories[id];
        cats = cats.includes(c) ? cats.filter((x) => x !== c) : [...cats, c];
        page = 0;
        return load();
      }
      case "prev":
      case "next":
        page += a === "next" ? 1 : -1;
        window.scrollTo(0, 0);
        return load();
      case "remove":
        if (!confirm("Supprimer ce flux et conserver ses articles ?")) return;
        break;
      case "retry":
        if (!confirm("Effacer la synthèse et relancer le traitement ?")) return;
        break;
      case "oauth":
        if (location.hostname !== "127.0.0.1" || location.protocol !== "http:")
          return toast(
            "Utilisez http://127.0.0.1:8787 via le serveur ou un tunnel SSH.",
          );
        break;
      case "test":
        toast("Test en cours…");
        break;
    }
    b.disabled = true;
    const r = await api(a, { id: id || null });
    if (a === "logout") {
      location.href = "/login";
      return;
    }
    if (r.url) {
      location.assign(r.url);
      return;
    }
    if (a === "save") $("#modal").close();
    if (a === "test") return toast(r.message);
    if (a === "poll") toast("Relève demandée");
    if (a === "edition") return navigate("editions");
    await load();
  } catch (err) {
    toast(err.message);
  } finally {
    b.disabled = false;
  }
});
if (location.hash.startsWith("#admin")) {
  tab = "ai";
  navigate("admin");
  toast(
    location.hash === "#admin-ok"
      ? "Compte connecté"
      : "Connexion impossible. Vérifiez les autorisations.",
  );
  history.replaceState(null, "", "/");
} else navigate("home");
setInterval(() => {
  if (!document.hidden && ["home", "live"].includes(view) && !page && !q)
    load(true);
}, 20000);
