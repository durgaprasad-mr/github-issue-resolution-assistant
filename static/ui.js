const $ = (id) => document.getElementById(id),
  esc = (s) =>
    s
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll('"', "&quot;");
async function init() {
  $("go").disabled = true;
  let info;
  try {
    const response = await fetch("info");
    if (!response.ok) throw Error();
    info = await response.json();
  } catch {
    $("meta").textContent = "Index unavailable. Check that the local server is running, then reload.";
    return;
  }
  $("meta").textContent =
    `${info.repo}  ·  ${info.count} closed issues  ·  ${info.model}`;
  info.modes.forEach((m) => $("mode").add(new Option(m, m)));
  $("go").disabled = false;
  if (info.repo !== "pallets/flask") {
    $("examples").remove();
    return;
  }
  for (let [title, q] of Object.entries({
    "Upload limit":
      "Where do I configure MAX_CONTENT_LENGTH for Waitress HTTP requests?",
    "Large file rejected":
      "My file is refused because it is too big. Where can I raise the maximum allowed upload?",
    "Streaming context":
      "Flask streaming generator leaves context after client disconnect",
    "Invalid JSON": "jsonify emits invalid JSON for NaN and Infinity",
  })) {
    let b = document.createElement("button");
    b.textContent = title;
    b.onclick = () => {
      $("q").value = q;
      document.querySelector("form").requestSubmit();
    };
    $("examples").append(b);
  }
}
init();
document.querySelector("form").onsubmit = async (e) => {
  e.preventDefault();
  if ($("go").disabled) return;
  $("go").disabled = true;
  let mode = $("mode").value;
  $("results").textContent = "Ranking discussions…";
  try {
    let repo = $("repo").value.trim();
    let response = await fetch(repo ? "live-search" : "search", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ q: $("q").value, mode, repo }),
    });
    let data = await response.json();
    if (!response.ok) throw Error(data.error || "Search failed");
    let { matches, supported, confidence, source } = data;
    let top = matches[0],
      out = supported
        ? `<section><b>Suggested next step · ${esc(top.id)}</b><blockquote>“${esc(top.proof.quote)}”</blockquote><a target="_blank" rel="noopener" href="${esc(top.proof.url)}">Read the original comment ↗</a> <small> · Exact excerpt, not a verified fix</small></section>`
        : `<section class="weak"><b>Not enough evidence for a fix</b><p>${matches.length ? "The closest discussion lacks clear resolution evidence or a strong enough match." : "No close matches in this collection. Try including a specific error or function name."}</p></section>`;
    $("results").innerHTML =
      out +
      `<h2>Related discussions <small> · ${mode}${source === "live" ? " · live from GitHub" : ""} · confidence ${Math.round((confidence || 0) * 100)}%</small></h2>` +
      matches
        .map(
          (r) =>
            `<details><summary>${esc(r.title)}<small>${esc(r.id)} · Closed ${esc(r.closed)} · Score ${r.score.toFixed(3)}</small></summary><p>${esc(r.excerpt)}</p><small>Matched search terms: ${esc(r.words.join(", ") || "none")}</small><p><a href="${esc(r.url)}" target="_blank" rel="noopener">View issue ↗</a> ${r.proof ? ` · <a target="_blank" rel="noopener" href="${esc(r.proof.url)}">Possible resolution ↗</a>` : ""}</p></details>`,
        )
        .join("");
  } catch {
    $("results").textContent =
      "Search failed. " + (e.message && e.message !== "Search failed" ? e.message : "Check the local server and enter at least two characters.");
  } finally {
    $("go").disabled = false;
  }
};
