// Clean Word field codes and numeric-only titles in generated content.
// Called by preprocess.mjs after content/ is written. Does not touch the vault.
import fs from "node:fs/promises"
import path from "node:path"
import { fileURLToPath } from "node:url"

const RE_BRACKET = new RegExp("\\[\\s*HYPERLINK(?:\\s+\"[^\"]*\")?(?:\\s+\\\\[A-Za-z*]+(?:\\s+\"[^\"]*\")?)*\\s*([^\\]\\n]*)\\]", "g")
const RE_FOOT = new RegExp("HYPERLINK\\s+\"[^\"]*\"\\s+\\\\l\\s+\"[^\"]*footnote[^\"]*\"\\s*(\\d+)(?=[A-Za-z\u00c0-\u00ff])", "g")
const RE_INCLUDE = new RegExp("INCLUDEPICTURE\\s+\"[^\"]*\"(?:\\s+\\\\\\*\\s*MERGEFORMAT\\w*)?(?:\\s+\\\\[A-Za-z]+)*\\s*", "g")
const RE_TOC = new RegExp("\\bTOC(?:\\s+\\\\[A-Za-z*]+(?:\\s+\"[^\"]*\")?)*\\s*", "g")
const RE_PAGEREF = new RegExp("\\bPAGEREF\\s+\\S+(?:\\s+\\\\[A-Za-z*]+)*\\s*", "g")
const RE_HYPER = new RegExp("HYPERLINK(?:\\s+\"[^\"]*\")?(?:\\s+\\\\[A-Za-z*]+(?:\\s+\"[^\"]*\")?)*\\s*", "g")
const RE_MERGE = new RegExp("MERGEFORMAT\\w*", "g")
const RE_PAGE = new RegExp("^[ \\t]*PAGE\\s+\\d+[ \\t]*$\\n?", "gm")
const RE_GREEK = new RegExp("</?(?:greek|nobr)>", "gi")
const RE_DOTS = new RegExp("[ \\t]*\u00b7(?:\\s*\u00b7)+[ \\t]*", "g")

export function cleanWordFields(input) {
  let s = String(input)
  s = s.replace(RE_BRACKET, (_m, disp) => String(disp).trim())
  s = s.replace(RE_FOOT, "$1 ")
  s = s.replace(RE_INCLUDE, "")
  s = s.replace(RE_TOC, "")
  s = s.replace(RE_PAGEREF, "")
  s = s.replace(RE_HYPER, "")
  s = s.replace(RE_MERGE, "")
  s = s.replace(RE_PAGE, "")
  s = s.replace(/\f/g, "\n")
  s = s.replace(/\x07/g, " · ")
  s = s.replace(RE_DOTS, " · ")
  s = s.replace(RE_GREEK, "")
  return s
}


function fmTitle(text) {
  const m = /^---\r?\n([\s\S]*?)\r?\n---/.exec(text)
  if (!m) return ''
  const t = /^title:\s*(.*)$/m.exec(m[1])
  if (!t) return ''
  return t[1].trim().replace(/^["']|["']$/g, '').trim()
}

function prettySlug(slug) {
  return slug
    .replace(/\.md$/, '')
    .replace(/[-_]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
    .replace(/\b\w/g, (c) => c.toUpperCase())
}

async function workTitleFor(contentDir, author, stem) {
  const p = path.join(contentDir, 'works', author, stem + '.md')
  try {
    const raw = await fs.readFile(p, 'utf8')
    const t = fmTitle(raw)
    if (t && !/^\d{1,4}$/.test(t)) return t
  } catch {}
  return ''
}


async function vaultTitle(authorSlug, stem) {
  const root = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "..", "VaultTheology", "Authors")
  let authors = []
  try { authors = await fs.readdir(root) } catch { return "" }
  const authorDir = authors.find((a) => a.toLowerCase() === authorSlug.toLowerCase())
  if (!authorDir) return ""
  const atomRoot = path.join(root, authorDir, "Atomized")
  let works = []
  try { works = await fs.readdir(atomRoot) } catch { return "" }
  const workDir = works.find((w) => w.toLowerCase().replace(/_/g, "-") === stem.toLowerCase())
  if (!workDir) return ""
  try {
    const raw = await fs.readFile(path.join(atomRoot, workDir, "001.md"), "utf8")
    const t = fmTitle(raw)
    if (t && !/^\d{1,4}$/.test(t)) return t
  } catch {}
  return ""
}

export async function cleanContentTree(contentDir) {
  const stats = {
    filesCleaned: 0,
    hyperlinkFiles: 0,
    mergeFiles: 0,
    pagerefFiles: 0,
    tocFiles: 0,
    bellFiles: 0,
    pageFieldFiles: 0,
    greekFiles: 0,
    numericTitles: 0,
    titlesFixed: 0,
  }
  const walk = async (dir) => {
    for (const e of await fs.readdir(dir, { withFileTypes: true })) {
      const p = path.join(dir, e.name)
      if (e.isDirectory()) { await walk(p); continue }
      if (!e.name.endsWith('.md')) continue
      const raw = await fs.readFile(p, 'utf8')
      let out = raw
      const before = {
        hyper: raw.includes('HYPERLINK'),
        merge: raw.includes('MERGEFORMAT'),
        pageref: raw.includes('PAGEREF'),
        toc: raw.includes('TOC \\\\o'),
        bell: raw.includes('\x07'),
        page: /^[ \t]*PAGE\s+\d+[ \t]*$/m.test(raw),
        greek: RE_GREEK.test(raw),
      }
      out = cleanWordFields(out)
      const rel = path.relative(contentDir, p).split(path.sep)
      const title = fmTitle(out)
      if (/^\d{1,4}$/.test(title) && rel[0] === 'testi' && rel.length >= 4) {
        stats.numericTitles++
        const author = rel[1]
        const stem = e.name.slice(0, -3)
        const nice = (await vaultTitle(author, stem)) || (await workTitleFor(contentDir, author, stem)) || prettySlug(stem)
        if (nice && nice !== title) {
          out = out.replace(/^title:.*$/m, 'title: ' + JSON.stringify(nice))
          const esc = title.replace(/[.*+?^${}()|[\\]\\\\]/g, '\\\\$&')
          out = out.replace(new RegExp('data-title="' + esc + '"', 'g'), 'data-title="' + nice.replace(/"/g, '&quot;') + '"')
          stats.titlesFixed++
        }
      }
      const generic = fmTitle(out)
      if (rel[0] === 'testi' && rel.length >= 4 && /^(scheda|documenta|documenta omnia)$/i.test(generic)) {
        const author = rel[1]
        const stem = e.name.slice(0, -3)
        const meta = await vaultTitle(author, stem)
        const authorName = (/^author:\s*(.*)$/m.exec(out) || [])[1] || ''
        const who = (meta && meta.toLowerCase() !== generic.toLowerCase()) ? meta : authorName.replace(/^["']|["']$/g, '').replace(/_/g, ' ').trim()
        let nice = generic
        if (/^scheda$/i.test(generic) && who) nice = who
        else if (/^documenta/i.test(generic) && who && !generic.toLowerCase().includes(who.toLowerCase())) nice = who + ' — ' + generic
        if (nice !== generic) {
          out = out.replace(/^title:.*$/m, 'title: ' + JSON.stringify(nice))
          out = out.split('data-title="' + generic + '"').join('data-title="' + nice.replace(/"/g, '&quot;') + '"')
          stats.genericTitles = (stats.genericTitles || 0) + 1
        }
      }
      if (out !== raw) {
        await fs.writeFile(p, out)
        stats.filesCleaned++
        if (before.hyper) stats.hyperlinkFiles++
        if (before.merge) stats.mergeFiles++
        if (before.pageref) stats.pagerefFiles++
        if (before.toc) stats.tocFiles++
        if (before.bell) stats.bellFiles++
        if (before.page) stats.pageFieldFiles++
        if (before.greek) stats.greekFiles++
      }
    }
  }
  await walk(contentDir)
  return stats
}

export async function syncSearchTitles(contentDir) {
  const zlib = await import('node:zlib')
  const dataPath = path.join(contentDir, '..', 'data', 'atom_search.json.gz')
  let data
  try {
    data = JSON.parse(zlib.gunzipSync(await fs.readFile(dataPath)).toString('utf8'))
  } catch {
    return { searchTitlesFixed: 0 }
  }
  let fixed = 0
  for (const key of Object.keys(data)) {
    const slug = key.split('#')[0]
    const file = path.join(contentDir, slug + '.md')
    let title = ''
    try {
      const raw = await fs.readFile(file, 'utf8')
      title = fmTitle(raw)
    } catch {}
    if (title && data[key] && data[key].title !== title) {
      data[key].title = title
      fixed++
    }
  }
  await fs.writeFile(dataPath, zlib.gzipSync(Buffer.from(JSON.stringify(data))))
  return { searchTitlesFixed: fixed }
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const dir = process.argv[2] || path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'content')
  const s = await cleanContentTree(dir)
  console.log(JSON.stringify(s))
}

