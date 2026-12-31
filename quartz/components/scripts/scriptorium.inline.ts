// Scriptorium — reading aids & navigation enhancements for Teologia cattolica (31 Dec 2026):
// quick links in the navigation column, text-size control and close button in the
// work contents, reading-progress bar and percentage, previous/next cards at the
// end of each part, and the Graph View moved to a compact button in the
// navigation column.
const root = document.documentElement

function mountQuickNav() {
  const left = document.querySelector<HTMLElement>("#quartz-body > .sidebar.left")
  if (!left || left.querySelector(".rd-quick")) return
  const nav = document.createElement("nav")
  nav.className = "rd-quick"
  nav.setAttribute("aria-label", "Navigazione principale")
  const source: [string, string][] = [
    ["opere", "Opere"],
    ["brani", "Brani"],
    ["cerca", "Cerca"],
    ["naviga", "Aggregatori"],
  ]
  const here = location.pathname.replace(/\/$/, "")
  for (const [slug, label] of source) {
    const a = document.createElement("a")
    a.href = "/" + slug
    a.textContent = label
    if (here === "/" + slug || here.endsWith("/" + slug)) a.setAttribute("aria-current", "page")
    nav.append(a)
  }
  const explorer = left.querySelector(".explorer")
  if (explorer) left.insertBefore(nav, explorer)
  else left.append(nav)
}

// Graph View: keep the component (and its behaviour) but park it, compact, at the
// bottom of the navigation column.
function mountGraph() {
  const left = document.querySelector<HTMLElement>("#quartz-body > .sidebar.left")
  const graph = document.querySelector<HTMLElement>(".graph")
  if (!left || !graph || graph.classList.contains("bc-graph-compact")) return
  graph.classList.add("bc-graph-compact")
  left.append(graph)
}

function mountReader() {
  const reader = document.querySelector<HTMLElement>(".atom-reader")
  if (!reader) return
  const crumb = reader.querySelector<HTMLElement>(".ar-crumb")
  if (!crumb) return
  if (reader.dataset.bcMounted) return
  reader.dataset.bcMounted = "1"

  const toc = reader.querySelector<HTMLElement>(".ar-toc")
  if (toc && !toc.querySelector(".rd-tools")) {
    const close = document.createElement("button")
    close.type = "button"
    close.className = "rd-close-toc"
    close.textContent = "Chiudi indice ×"
    close.addEventListener("click", () =>
      reader.querySelector(".ar-shell")?.classList.remove("toc-open"),
    )
    toc.prepend(close)
    const tools = document.createElement("div")
    tools.className = "rd-tools"
    tools.innerHTML =
      '<span>Testo</span><span><button type="button" data-size="-1" aria-label="Riduci testo">A−</button> <button type="button" data-size="1" aria-label="Ingrandisci testo">A+</button></span>'
    toc.append(tools)
    tools.addEventListener("click", (e) => {
      const b = (e.target as HTMLElement).closest("button")
      if (!b) return
      const cur = Number(root.dataset.bcSize || "0")
      const delta = Math.max(-2, Math.min(4, cur + Number(b.dataset.size)))
      root.dataset.bcSize = String(delta)
      applySize()
    })
  }

  const end = document.createElement("div")
  end.className = "rd-endnav"
  end.innerHTML =
    '<button type="button" data-dir="prev"><small>← Precedente</small><span></span></button><button type="button" data-dir="next"><small>Successivo →</small><span></span></button>'
  reader.append(end)
  end.addEventListener("click", (e) => {
    const b = (e.target as HTMLElement).closest("button") as HTMLButtonElement | null
    if (!b || b.disabled) return
    reader.querySelector<HTMLButtonElement>(".ar-" + b.dataset.dir)?.click()
  })

  let progress = document.querySelector<HTMLElement>(".rd-progress-wrap")
  if (!progress) {
    progress = document.createElement("div")
    progress.className = "rd-progress-wrap"
    progress.setAttribute("role", "progressbar")
    progress.setAttribute("aria-label", "Avanzamento di lettura")
    progress.setAttribute("aria-valuemin", "0")
    progress.setAttribute("aria-valuemax", "100")
    progress.innerHTML = '<div class="rd-progress"></div>'
    document.body.append(progress)
  }
  const percent = document.createElement("span")
  percent.className = "rd-percent"
  const bar = reader.querySelector<HTMLElement>(".ar-bar")
  const anchor = bar?.querySelector(".ar-lang") || bar?.querySelector(".ar-pager")
  if (anchor) anchor.before(percent)
  else bar?.append(percent)

  function update() {
    const pane = reader!.querySelector<HTMLElement>(".ar-pane")
    if (!pane || !progress) return
    const r = pane.getBoundingClientRect()
    const distance = Math.max(1, r.height - window.innerHeight + 100)
    const p = Math.round(Math.max(0, Math.min(1, (100 - r.top) / distance)) * 100)
    ;(progress.firstElementChild as HTMLElement).style.width = p + "%"
    progress.setAttribute("aria-valuenow", String(p))
    percent.textContent = p + "%"
    percent.title = "Avanzamento in questa parte: " + p + "%"
    const links = [...reader!.querySelectorAll<HTMLElement>(".ar-toc-link")]
    const active = links.findIndex((l) => l.classList.contains("active"))
    for (const b of end.querySelectorAll<HTMLButtonElement>("button")) {
      const dir = b.dataset.dir
      b.disabled = !!reader!.querySelector<HTMLButtonElement>(".ar-" + dir)?.disabled
      const target = active >= 0 ? links[active + (dir === "prev" ? -1 : 1)] : null
      const span = b.querySelector("span")!
      span.textContent = target ? target.textContent : dir === "prev" ? "Parte precedente" : "Parte successiva"
    }
  }
  let queued = false
  function schedule() {
    if (!queued) {
      queued = true
      requestAnimationFrame(() => {
        queued = false
        update()
      })
    }
  }
  window.addEventListener("scroll", schedule, { passive: true })
  window.addEventListener("resize", schedule)
  window.addEventListener("hashchange", schedule)
  new MutationObserver(schedule).observe(crumb, { childList: true, subtree: true })
  reader.addEventListener("click", () => setTimeout(update, 50))
  update()
}

function applySize() {
  const delta = Number(root.dataset.bcSize || "0")
  if (!delta) {
    root.style.removeProperty("--bc-readsize")
    return
  }
  root.style.setProperty("--bc-readsize", 1.1 + delta * 0.08 + "rem")
}

function init() {
  mountQuickNav()
  mountGraph()
  mountReader()
  applySize()
  if (document.querySelector(".atom-reader") && !document.querySelector(".ar-crumb")) {
    setTimeout(mountReader, 80)
  }
}

document.addEventListener("nav", init)
if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", init)
} else {
  init()
}
