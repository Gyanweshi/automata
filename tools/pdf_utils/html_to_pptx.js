#!/usr/bin/env node
// Generic HTML slide-deck -> PPTX exporter. Renders each `.slide` element via
// headless Chromium screenshot and packs the images into a pptx.
//
// Usage:
//   node tools/pdf_utils/html_to_pptx.js --input deck.html --output deck.pptx
//
// Options:
//   --input <path>       HTML file to render (required)
//   --output <path>      Output .pptx path (required)
//   --scale <number>     deviceScaleFactor, default 1.5
//   --format png|jpeg    Screenshot format, default jpeg
//   --quality <0-100>    JPEG quality, default 90 (ignored for png)
//   --width <px>         Viewport width, default 1600
//   --height <px>        Viewport height, default 900
//   --wait <ms>          Delay after activating each slide, default 350
//   --selector <css>     Slide selector, default ".slide"
//   --keep-shots         Don't delete the intermediate screenshot folder
//   --links              Overlay each <a href> as a clickable hotspot on its slide: external links open the URL,
//                        in-deck links (href="#id") jump to the slide holding that id (works in slideshow mode)
//   --line-spacing relative  (with --editable) Write line spacing as a multiple of each font's own line
//                        height instead of exact points: use it for decks going to Google Slides
//   --nowrap-pad <fraction>  (with --editable) Widen one-line text boxes by this share of their width
//                        (plus 6px) on their free side, since Google Slides always wraps text to its box
//   --allow-internal     Export even when scripts/check_client_copy.py finds internal-note wording
//   --allow-furniture    Export even when scripts/check_deck.py finds topic-label titles, labels above titles,
//                        footers, slide numbers or repeated logos
//                        (version trails, vault paths, approval status, client named in the third person).
//                        The check runs before every export; use this only for an internal deck.
//   --videos             Embed each <video data-pptx="file.mp4" data-cover="poster.jpg"> as a playable
//                        video in its slide (paths relative to the HTML file)
//   --editable           Rebuild each slide from its DOM instead of one screenshot: text becomes native
//                        text boxes (font, size, weight, colour, links), flat backgrounds and borders
//                        become shapes, and only pictures (img, svg, canvas, video, background-image)
//                        stay images. Fonts are referenced by name, so the viewer needs them installed
//                        or embedded (PowerPoint: File > Options > Save > Embed fonts).
//
// In both modes a slide's data-presenter-notes attribute becomes its speaker notes.

const fs = require("fs");
const path = require("path");
const { spawnSync } = require("child_process");
const { chromium } = require("playwright");
const pptxgen = require("pptxgenjs");

const SLIDE_W_IN = 13.333;
const SLIDE_H_IN = 7.5;

// Runs inside the page. Returns the drawable items of one slide, in paint order, in CSS px
// relative to the slide's top-left corner.
function extractSlide({ index, selector }) {
  const slide = [...document.querySelectorAll(selector)][index];
  const S = slide.getBoundingClientRect();
  const items = [];

  const probe = document.createElement("canvas").getContext("2d");
  const rgba = (value) => {
    if (!value || value === "transparent") return null;
    const m = value.match(/^rgba?\(([\d.]+)[ ,]+([\d.]+)[ ,]+([\d.]+)(?:[ ,/]+([\d.]+%?))?\)$/);
    let r, g, b, a;
    if (m) {
      [r, g, b] = [m[1], m[2], m[3]].map(Number);
      a = m[4] === undefined ? 1 : m[4].endsWith("%") ? parseFloat(m[4]) / 100 : Number(m[4]);
    } else {
      probe.clearRect(0, 0, 1, 1);
      probe.fillStyle = "#000";
      probe.fillStyle = value;
      probe.fillRect(0, 0, 1, 1);
      [r, g, b, a] = probe.getImageData(0, 0, 1, 1).data;
      a /= 255;
    }
    return a < 0.01 ? null : { r, g, b, a };
  };
  const hex = (c) => [c.r, c.g, c.b].map((v) => Math.round(v).toString(16).padStart(2, "0")).join("").toUpperCase();
  // Opaque colour behind an element, used to flatten translucent text colours.
  const backdrop = (el) => {
    for (let n = el; n; n = n.parentElement) {
      const c = rgba(getComputedStyle(n).backgroundColor);
      if (c && c.a > 0.5) return c;
    }
    return { r: 255, g: 255, b: 255, a: 1 };
  };
  const flatten = (c, alpha, el) => {
    const a = c.a * alpha;
    if (a >= 0.99) return hex(c);
    const b = backdrop(el);
    return hex({ r: c.r * a + b.r * (1 - a), g: c.g * a + b.g * (1 - a), b: c.b * a + b.b * (1 - a) });
  };

  // Visible part of an element: its box cut by every ancestor that clips overflow, and by the slide.
  const clipRect = (el) => {
    const r = el.getBoundingClientRect();
    let [l, t, rr, bb] = [r.left, r.top, r.right, r.bottom];
    for (let n = el.parentElement; n && n !== document.body; n = n.parentElement) {
      const cs = getComputedStyle(n);
      if (cs.overflowX !== "visible" || cs.overflowY !== "visible" || n === slide) {
        const p = n.getBoundingClientRect();
        l = Math.max(l, p.left); t = Math.max(t, p.top); rr = Math.min(rr, p.right); bb = Math.min(bb, p.bottom);
      }
      if (n === slide) break;
    }
    return rr - l < 1 || bb - t < 1 ? null : { x: l - S.left, y: t - S.top, w: rr - l, h: bb - t };
  };

  const isInline = (el) => el.tagName === "BR" || getComputedStyle(el).display === "inline";
  const isPicture = (el) => ["IMG", "SVG", "CANVAS", "VIDEO", "PICTURE", "IFRAME", "OBJECT", "EMBED"]
    .includes(el.tagName.toUpperCase());
  // A link target as a string: the URL, or "slide:N" for an in-deck link (href="#id") to the slide
  // that is, or holds, the element with that id.
  const linkOf = (el) => {
    const a = el.closest("a[href]");
    if (!a) return null;
    const href = a.getAttribute("href");
    if (href.startsWith("#") && href.length > 1) {
      const target = document.getElementById(decodeURIComponent(href.slice(1)));
      const n = target ? [...document.querySelectorAll(selector)].findIndex((s) => s === target || s.contains(target)) : -1;
      return n >= 0 ? `slide:${n + 1}` : null;
    }
    return /^(https?:|mailto:)/.test(a.href) ? a.href : null;
  };

  const familyOf = (cs) => {
    const first = cs.fontFamily.split(",")[0].trim().replace(/^["']|["']$/g, "");
    return /^(sans-serif|serif|system-ui|ui-sans-serif|-apple-system|monospace)$/i.test(first) ? "Arial" : first;
  };
  // Static font installs name each weight as its own family ("Inter SemiBold"); 700 is the base family in bold.
  const WEIGHT_NAMES = { 100: "Thin", 200: "ExtraLight", 300: "Light", 500: "Medium", 600: "SemiBold", 800: "ExtraBold", 900: "Black" };
  const faceOf = (cs) => {
    const w = Math.round(Number(cs.fontWeight) / 100) * 100;
    const fam = familyOf(cs);
    if (w === 700 || w === 400 || fam === "Arial") return { fontFace: fam, bold: w >= 600 };
    return { fontFace: `${fam} ${WEIGHT_NAMES[w]}`, bold: false };
  };

  const transform = (text, cs) => {
    if (cs.textTransform === "uppercase") return text.toUpperCase();
    if (cs.textTransform === "lowercase") return text.toLowerCase();
    if (cs.textTransform === "capitalize") return text.replace(/\b\w/g, (c) => c.toUpperCase());
    return text;
  };

  // Collect the inline runs of a block, stopping at nested blocks (they become their own items).
  const collectRuns = (block, opacity, runs, textNodes, decorations) => {
    for (const node of block.childNodes) {
      if (node.nodeType === Node.TEXT_NODE) {
        if (!node.textContent.trim() && !runs.length) continue;
        const el = node.parentElement;
        const cs = getComputedStyle(el);
        const c = rgba(cs.webkitTextFillColor) || rgba(cs.color) || { r: 0, g: 0, b: 0, a: 1 };
        const preserve = /^(pre|pre-wrap|break-spaces)$/.test(cs.whiteSpace);
        const text = transform(preserve ? node.textContent : node.textContent.replace(/\s+/g, " "), cs);
        textNodes.push(node);
        const link = linkOf(el);
        runs.push({
          text,
          options: {
            ...faceOf(cs),
            fontSizePx: parseFloat(cs.fontSize),
            italic: cs.fontStyle === "italic" || undefined,
            color: flatten(c, opacity, el),
            charSpacingPx: parseFloat(cs.letterSpacing) || 0,
            // PowerPoint underlines hyperlinks by default, so say "none" when the page shows none.
            underline: cs.textDecorationLine.includes("underline")
              ? { style: "sng", color: flatten(rgba(cs.textDecorationColor) || c, opacity, el) }
              : link ? { style: "none" } : undefined,
            strike: cs.textDecorationLine.includes("line-through") ? "sngStrike" : undefined,
            hyperlink: link || undefined,
          },
        });
      } else if (node.nodeType === Node.ELEMENT_NODE) {
        const cs = getComputedStyle(node);
        if (cs.display === "none" || cs.visibility === "hidden") continue;
        if (node.tagName === "BR") {
          if (runs.length) runs[runs.length - 1].options.breakLine = true;
          continue;
        }
        if (!isInline(node) || isPicture(node)) continue;
        const bg = rgba(cs.backgroundColor);
        if (bg) {
          for (const r of node.getClientRects()) {
            decorations.push({ kind: "rect", x: r.left - S.left, y: r.top - S.top, w: r.width, h: r.height,
              fill: hex(bg), transparency: Math.round((1 - bg.a * opacity) * 100), radius: parseFloat(cs.borderTopLeftRadius) || 0 });
          }
        }
        collectRuns(node, opacity * Number(cs.opacity), runs, textNodes, decorations);
      }
    }
  };

  const emitText = (el, cs, opacity) => {
    const runs = [];
    const textNodes = [];
    const decorations = [];
    collectRuns(el, opacity, runs, textNodes, decorations);
    if (!runs.some((r) => r.text.trim())) return;
    // Trim the whitespace that collapses away at the edges of the block.
    runs[0].text = runs[0].text.replace(/^\s+/, "");
    const last = runs[runs.length - 1];
    last.text = last.text.replace(/\s+$/, "");
    runs.forEach((r) => { if (r.options.breakLine) r.text = r.text.replace(/\s+$/, ""); });

    const range = document.createRange();
    const rects = [];
    for (const n of textNodes) {
      range.selectNodeContents(n);
      rects.push(...[...range.getClientRects()].filter((r) => r.width > 0 && r.height > 0));
    }
    if (!rects.length) return;
    const fontPx = parseFloat(cs.fontSize);
    const lineH = cs.lineHeight === "normal" ? fontPx * 1.2 : parseFloat(cs.lineHeight);
    // The font's own line height ("line-height: normal"), for --line-spacing relative.
    const probeLine = document.createElement("div");
    probeLine.style.cssText = `position:absolute;visibility:hidden;white-space:nowrap;line-height:normal;font-family:${cs.fontFamily};font-size:${cs.fontSize};font-weight:${cs.fontWeight};font-style:${cs.fontStyle}`;
    probeLine.textContent = "Hg";
    document.body.appendChild(probeLine);
    const naturalH = probeLine.getBoundingClientRect().height || fontPx * 1.2;
    probeLine.remove();
    const tops = [];
    for (const r of rects) if (!tops.some((t) => Math.abs(t - r.top) < lineH * 0.5)) tops.push(r.top);
    const lines = tops.length;
    const tl = Math.min(...rects.map((r) => r.left));
    const tr = Math.max(...rects.map((r) => r.right));
    const tt = Math.min(...rects.map((r) => r.top));
    const contentH = Math.max(...rects.filter((r) => Math.abs(r.top - tt) < 1).map((r) => r.height));

    // Wrapped text keeps the block's own width so it breaks where the browser broke it.
    const box = el.getBoundingClientRect();
    const padL = parseFloat(cs.paddingLeft) + parseFloat(cs.borderLeftWidth);
    const padR = parseFloat(cs.paddingRight) + parseFloat(cs.borderRightWidth);
    // In a flex or grid box, loose text is its own anonymous item: measure the text, not the box.
    const flexy = /flex|grid/.test(cs.display);
    let x = flexy ? tl : box.left + padL;
    let w = flexy ? tr - tl : box.width - padL - padR;
    const align = { center: "center", right: "right", end: "right", justify: "justify" }[cs.textAlign] || "left";
    // Lines that all end at a <br> never wrap, so the box must not wrap either: it can be as tight as the text.
    const softWraps = lines > runs.filter((r) => r.options.breakLine).length + 1;
    if (softWraps) {
      // A hair of slack so a line that exactly fits in Chromium does not break early in PowerPoint.
      // More than this lets the last word of a line jump up and changes the wrap.
      const slack = Math.max(1, w * 0.005);
      if (align === "center") x -= slack / 2;
      else if (align === "right") x -= slack;
      w += slack;
    } else if (align === "left" && tl > x + 1) {
      // The text starts after something drawn as its own item (an inline-block mark such as "✓"):
      // start the box where the text starts, or the two overlap.
      w = Math.max(x + w - tl, tr - tl);
      x = tl;
    } else {
      x = Math.min(x, tl);
      w = Math.max(w, tr - x);
    }
    items.push(...decorations);
    items.push({
      kind: "text",
      x: x - S.left,
      y: tt - (lineH - contentH) / 2 - S.top,
      w,
      h: lines * lineH,
      lineHeightPx: lineH,
      naturalLineHeightPx: naturalH,
      wrap: softWraps,
      align,
      runs,
    });
  };

  const hasInlineText = (el) => [...el.childNodes].some((n) =>
    (n.nodeType === Node.TEXT_NODE && n.textContent.trim()) ||
    (n.nodeType === Node.ELEMENT_NODE && isInline(n) && !isPicture(n) && n.textContent.trim()));

  const walk = (el, opacity) => {
    const cs = getComputedStyle(el);
    if (cs.display === "none" || cs.visibility === "hidden") return;
    const op = opacity * Number(cs.opacity);
    if (op < 0.01) return;
    if (cs.display === "contents") {
      for (const child of el.children) walk(child, op);
      return;
    }
    const r = clipRect(el);

    if (r && el !== slide) {
      const bg = rgba(cs.backgroundColor);
      const radius = parseFloat(cs.borderTopLeftRadius) || 0;
      const sides = ["Top", "Right", "Bottom", "Left"].map((s) => ({
        side: s, w: parseFloat(cs[`border${s}Width`]) || 0,
        c: cs[`border${s}Style`] === "none" ? null : rgba(cs[`border${s}Color`]),
      })).filter((b) => b.w > 0 && b.c);
      const uniform = sides.length === 4 && sides.every((b) => b.w === sides[0].w && hex(b.c) === hex(sides[0].c));
      if (bg || uniform) {
        items.push({
          kind: "rect", ...r, radius: Math.min(radius, r.w / 2, r.h / 2),
          fill: bg ? hex(bg) : null, transparency: bg ? Math.round((1 - bg.a * op) * 100) : 100,
          line: uniform ? { color: hex(sides[0].c), width: sides[0].w, transparency: Math.round((1 - sides[0].c.a * op) * 100) } : null,
        });
      }
      if (!uniform) {
        const box = el.getBoundingClientRect();
        for (const b of sides) {
          const half = b.w / 2;
          const L = box.left - S.left, T = box.top - S.top, R = box.right - S.left, B = box.bottom - S.top;
          const seg = {
            Top: [L, T + half, R, T + half], Bottom: [L, B - half, R, B - half],
            Left: [L + half, T, L + half, B], Right: [R - half, T, R - half, B],
          }[b.side];
          items.push({ kind: "line", x1: seg[0], y1: seg[1], x2: seg[2], y2: seg[3], color: hex(b.c), width: b.w,
            transparency: Math.round((1 - b.c.a * op) * 100) });
        }
      }
    }

    if (isPicture(el) || (cs.backgroundImage !== "none" && el !== slide)) {
      if (r) items.push({ kind: "image", ...r, link: linkOf(el), alt: el.getAttribute("alt") || el.getAttribute("aria-label") || "" });
      if (isPicture(el)) return;
    }

    if (!isInline(el) && hasInlineText(el)) emitText(el, cs, op);
    // Inline children were drawn as runs; only descend into them for pictures or blocks inside them.
    const visit = (parent, o) => {
      for (const child of parent.children) {
        if (isInline(child) && !isPicture(child)) visit(child, o * Number(getComputedStyle(child).opacity));
        else walk(child, o);
      }
    };
    visit(el, op);
  };

  const slideCs = getComputedStyle(slide);
  const slideBg = rgba(slideCs.backgroundColor) || backdrop(slide.parentElement || slide);
  walk(slide, 1);
  return { background: hex(slideBg), backgroundImage: slideCs.backgroundImage !== "none", items };
}

// Turn ::before / ::after boxes into real spans so they can be measured and exported.
function materializePseudo(selector) {
  const style = document.createElement("style");
  style.textContent = ".pptx-nobefore::before{display:none!important}.pptx-noafter::after{display:none!important}";
  const jobs = [];
  for (const slide of document.querySelectorAll(selector)) {
    for (const el of [slide, ...slide.querySelectorAll("*")]) {
      for (const which of ["::before", "::after"]) {
        const cs = getComputedStyle(el, which);
        if (!cs.content || cs.content === "none" || cs.content === "normal" || cs.display === "none") continue;
        const span = document.createElement("span");
        for (const prop of cs) span.style.setProperty(prop, cs.getPropertyValue(prop));
        const m = cs.content.match(/^"(.*)"$/);
        span.textContent = m ? m[1].replace(/\\([0-9a-fA-F]{1,6}) ?/g, (_, h) => String.fromCodePoint(parseInt(h, 16))) : "";
        jobs.push({ el, which, span });
      }
    }
  }
  for (const { el, which, span } of jobs) {
    if (which === "::before") el.prepend(span); else el.append(span);
    el.classList.add(which === "::before" ? "pptx-nobefore" : "pptx-noafter");
  }
  document.head.appendChild(style);
  return jobs.length;
}

function parseArgs(argv) {
  const out = {};
  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    if (!arg.startsWith("--")) continue;
    const key = arg.slice(2);
    if (key === "keep-shots") {
      out.keepShots = true;
      continue;
    }
    if (key === "links") {
      out.links = true;
      continue;
    }
    if (key === "allow-internal") {
      out.allowInternal = true;
      continue;
    }
    if (key === "allow-furniture") {
      out.allowFurniture = true;
      continue;
    }
    if (key === "videos") {
      out.videos = true;
      continue;
    }
    if (key === "editable") {
      out.editable = true;
      continue;
    }
    out[key] = argv[i + 1];
    i += 1;
  }
  return out;
}

// Runs a repo check script (scripts/check_client_copy.py, scripts/check_deck.py) on the deck. Both open the deck
// in Chromium, so text its scripts write is checked. Returns "clean", "internal" (findings) or "unchecked" (no
// Python, or the check could not read the deck). Only "clean" lets an export go ahead.
function checkStatus(script, checkArgs) {
  const root = path.resolve(__dirname, "..", "..");
  const checker = path.join(root, "scripts", script);
  const candidates = [
    process.env.PYTHON,
    path.join(root, ".venv", process.platform === "win32" ? "Scripts\\python.exe" : "bin/python"),
    process.platform === "win32" ? "python" : "python3",
  ].filter(Boolean);
  for (const py of candidates) {
    if (py.includes(path.sep) && !fs.existsSync(py)) continue;
    const res = spawnSync(py, [checker, ...checkArgs], { stdio: "inherit" });
    if (res.error) continue;
    return res.status === 0 ? "clean" : res.status === 1 ? "internal" : "unchecked";
  }
  console.error(`${script} could not run: no Python found.`);
  return "unchecked";
}

// pptxgenjs hyperlink options for a link string from linkOf(): a URL, or "slide:N" for a jump to slide N.
const hyperlinkOf = (link, tooltip) => {
  if (!link) return undefined;
  const m = /^slide:(\d+)$/.exec(link);
  return m ? { slide: Number(m[1]), tooltip } : { url: link, tooltip };
};

// Register the relationship pptxgenjs leaves out for a text box's own hyperlink (r:id="rIdundefined").
// A URL box link carries its URL in the tooltip; a slide-jump box link carries "slide:N".
async function fixBoxLinks(file) {
  const JSZip = require("jszip");
  const zip = await JSZip.loadAsync(fs.readFileSync(file));
  for (const name of Object.keys(zip.files).filter((n) => /^ppt\/slides\/slide\d+\.xml$/.test(n))) {
    let xml = await zip.file(name).async("string");
    if (!xml.includes('r:id="rIdundefined"')) continue;
    const relsName = name.replace("slides/", "slides/_rels/") + ".rels";
    let rels = await zip.file(relsName).async("string");
    let next = Math.max(0, ...[...rels.matchAll(/Id="rId(\d+)"/g)].map((m) => Number(m[1]))) + 1;
    // pptxgenjs also copies the box link into each run, which brings back PowerPoint's underline. Drop those.
    xml = xml.replace(/<a:hlinkClick r:id="rIdundefined" invalidUrl="[^>]*?(?:\/>|>[\s\S]*?<\/a:hlinkClick>)/g, "");
    xml = xml.replace(/<a:hlinkClick r:id="rIdundefined" action="ppaction:\/\/hlinksldjump"[^>]*?(?:\/>|>[\s\S]*?<\/a:hlinkClick>)/g, "");
    xml = xml.replace(/<a:hlinkClick r:id="rIdundefined" tooltip="slide:(\d+)" action="ppaction:\/\/hlinksldjump"\/>/g, (_, n) => {
      const id = `rId${next++}`;
      rels = rels.replace("</Relationships>", `<Relationship Id="${id}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slide${n}.xml"/></Relationships>`);
      return `<a:hlinkClick r:id="${id}" action="ppaction://hlinksldjump"/>`;
    });
    // The tooltip is already XML-escaped, which is what the Target attribute needs too.
    xml = xml.replace(/<a:hlinkClick r:id="rIdundefined" tooltip="([^"]*)"/g, (_, tip) => {
      const id = `rId${next++}`;
      rels = rels.replace("</Relationships>", `<Relationship Id="${id}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" Target="${tip}" TargetMode="External"/></Relationships>`);
      return `<a:hlinkClick r:id="${id}" tooltip="${tip}"`;
    });
    if (xml.includes("rIdundefined")) throw new Error(`${name}: a hyperlink is still missing its target`);
    zip.file(name, xml);
    zip.file(relsName, rels);
  }
  fs.writeFileSync(file, await zip.generateAsync({ type: "nodebuffer", compression: "DEFLATE" }));
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  if (!args.input || !args.output) {
    console.error("Usage: node html_to_pptx.js --input <html> --output <pptx> [options]");
    process.exit(1);
  }

  const HTML = path.resolve(args.input);
  const OUT = path.resolve(args.output);
  const SCALE = args.scale ? Number(args.scale) : 1.5;
  const FORMAT = args.format === "png" ? "png" : "jpeg";
  const QUALITY = args.quality ? Number(args.quality) : 90;
  const WIDTH = args.width ? Number(args.width) : 1600;
  const HEIGHT = args.height ? Number(args.height) : 900;
  const WAIT = args.wait ? Number(args.wait) : 350;
  const SELECTOR = args.selector || ".slide";
  const SHOT_DIR = path.join(path.dirname(OUT), `.${path.basename(OUT, ".pptx")}-shots`);

  if (!fs.existsSync(HTML)) {
    console.error(`Input not found: ${HTML}`);
    process.exit(1);
  }

  const copyStatus = checkStatus("check_client_copy.py", [HTML]);
  if (copyStatus !== "clean" && !args.allowInternal) {
    console.error(copyStatus === "internal"
      ? "Export stopped: the deck has internal-note wording (list above). Fix the slides, or pass "
        + "--allow-internal for an internal deck."
      : "Export stopped: the client-copy check could not run (reason above), so the deck is not known to be "
        + "clean. Fix that and export again, or pass --allow-internal for an internal deck.");
    process.exit(1);
  }

  // Titles say the slide's point; no labels above titles, footers, slide numbers or repeated logos.
  const deckStatus = checkStatus("check_deck.py", ["--selector", SELECTOR, "--width", String(WIDTH),
    "--height", String(HEIGHT), HTML]);
  if (deckStatus !== "clean" && !args.allowFurniture) {
    console.error(deckStatus === "internal"
      ? "Export stopped: slide titles or furniture need fixing (list above). Fix the slides, or pass "
        + "--allow-furniture to export as it is."
      : "Export stopped: the deck check could not run (reason above). Fix that and export again, or pass "
        + "--allow-furniture to export without it.");
    process.exit(1);
  }

  fs.rmSync(SHOT_DIR, { recursive: true, force: true });
  fs.mkdirSync(SHOT_DIR, { recursive: true });

  const browser = await chromium.launch({
    headless: true,
    args: ["--disable-gpu", "--allow-file-access-from-files", "--font-render-hinting=none"],
  });
  const page = await browser.newPage({
    viewport: { width: WIDTH, height: HEIGHT },
    deviceScaleFactor: SCALE,
  });

  await page.goto(`file:///${HTML.replace(/\\/g, "/")}`, { waitUntil: "load" });
  await page.evaluate(() => Promise.all([
    document.fonts.ready,
    ...Array.from(document.images).map((img) =>
      img.complete ? Promise.resolve() : new Promise((r) => { img.onload = r; img.onerror = r; })
    ),
  ]));
  await page.waitForTimeout(800);

  await page.addStyleTag({
    content: `
      /* Decks often scroll inside a container with smooth scrolling or snap.
         Turn both off everywhere so each screenshot starts exactly at its slide. */
      *, *::before, *::after { scroll-behavior: auto !important; scroll-snap-type: none !important; }
      .nav-dots, .progress-bar, .progress, #editorToolbar, .et-edit-badge { display: none !important; }
      .slide { scroll-snap-align: none !important; }
      .reveal { opacity: 1 !important; transform: none !important; filter: none !important;
                transition: none !important; animation-name: none !important; }
      .slide:not(.visible) .reveal { opacity: 1 !important; }
    `,
  });

  const count = await page.locator(SELECTOR).count();
  if (count === 0) {
    console.error(`No elements matched selector "${SELECTOR}" — nothing to export.`);
    await browser.close();
    process.exit(1);
  }
  console.log(`Found ${count} slides — ${args.editable ? "rebuilding as editable shapes" : "screenshotting"} at ${SCALE}x (${FORMAT}, q${QUALITY})...`);
  if (args.editable) console.log(`  ${await page.evaluate(materializePseudo, SELECTOR)} ::before/::after boxes made measurable`);

  const shots = [];
  const slideLinks = [];
  const slideVideos = [];
  const slideNotes = [];
  const slideLayouts = [];
  for (let i = 0; i < count; i += 1) {
    await page.evaluate(({ index, selector }) => {
      const slides = [...document.querySelectorAll(selector)];
      slides.forEach((s, n) => s.classList.toggle("visible", n === index));
      slides[index].scrollIntoView({ block: "start" });
      document.documentElement.scrollTop = index * window.innerHeight;
    }, { index: i, selector: SELECTOR });
    await page.waitForTimeout(WAIT);

    const fit = await page.evaluate(({ index, selector }) => {
      const s = [...document.querySelectorAll(selector)][index];
      return { top: Math.round(s.getBoundingClientRect().top), over: s.scrollHeight - s.clientHeight };
    }, { index: i, selector: SELECTOR });
    if (Math.abs(fit.top) > 1) console.warn(`  slide ${i + 1}: starts ${fit.top}px from the top of the frame`);
    if (fit.over > 1) console.warn(`  slide ${i + 1}: content is ${fit.over}px taller than the slide and will be cut off`);

    slideNotes.push(await page.evaluate(({ index, selector }) =>
      [...document.querySelectorAll(selector)][index].getAttribute("data-presenter-notes") || "", { index: i, selector: SELECTOR }));

    const shot = path.join(SHOT_DIR, `slide-${String(i + 1).padStart(3, "0")}.${FORMAT}`);
    const screenshotOpts = { path: shot, fullPage: false, type: FORMAT };
    if (FORMAT === "jpeg") screenshotOpts.quality = QUALITY;
    await page.screenshot(screenshotOpts);
    shots.push(shot);

    if (args.editable) {
      const layout = await page.evaluate(extractSlide, { index: i, selector: SELECTOR });
      const origin = await page.evaluate(({ index, selector }) => {
        const r = [...document.querySelectorAll(selector)][index].getBoundingClientRect();
        return { x: r.left, y: r.top };
      }, { index: i, selector: SELECTOR });
      // Pictures are cut from the page with all text hidden, so text exists only as text boxes.
      const hide = await page.addStyleTag({ content: "*{-webkit-text-fill-color:transparent!important;text-shadow:none!important;text-decoration-color:transparent!important}" });
      let n = 0;
      for (const item of layout.items.filter((it) => it.kind === "image")) {
        n += 1;
        item.file = path.join(SHOT_DIR, `slide-${String(i + 1).padStart(3, "0")}-img${n}.${FORMAT}`);
        const clip = {
          x: Math.max(0, origin.x + item.x), y: Math.max(0, origin.y + item.y),
          width: Math.min(item.w, WIDTH - origin.x - item.x), height: Math.min(item.h, HEIGHT - origin.y - item.y),
        };
        const opts = { path: item.file, clip, type: FORMAT };
        if (FORMAT === "jpeg") opts.quality = QUALITY;
        await page.screenshot(opts);
      }
      await hide.evaluate((el) => el.remove());
      slideLayouts.push(layout);
    }

    slideLinks.push(args.links && !args.editable ? await page.evaluate(({ index, selector }) => {
      const slide = [...document.querySelectorAll(selector)][index];
      const top = slide.getBoundingClientRect();
      const all = [...document.querySelectorAll(selector)];
      return [...slide.querySelectorAll('a[href^="http"], a[href^="#"]')].map((a) => {
        const r = a.getBoundingClientRect();
        const box = { x: r.left - top.left, y: r.top - top.top, w: r.width, h: r.height };
        const href = a.getAttribute("href");
        if (!href.startsWith("#")) return { url: a.href, ...box };
        // An in-deck link (#id) jumps to the slide that is, or holds, the element with that id.
        const target = href.length > 1 ? document.getElementById(decodeURIComponent(href.slice(1))) : null;
        const n = target ? all.findIndex((s) => s === target || s.contains(target)) : -1;
        return n >= 0 ? { slide: n + 1, ...box } : null;
      }).filter((l) => l && l.w >= 8 && l.h >= 8 && l.x >= 0 && l.y >= 0 && l.x < top.width && l.y < top.height);
    }, { index: i, selector: SELECTOR }) : []);

    slideVideos.push(args.videos ? await page.evaluate(({ index, selector }) => {
      const slide = [...document.querySelectorAll(selector)][index];
      const top = slide.getBoundingClientRect();
      return [...slide.querySelectorAll("video[data-pptx]")].map((v) => {
        const r = v.getBoundingClientRect();
        return { file: v.dataset.pptx, cover: v.dataset.cover || "", x: r.left - top.left, y: r.top - top.top, w: r.width, h: r.height };
      });
    }, { index: i, selector: SELECTOR }) : []);

    if ((i + 1) % 20 === 0) console.log(`  ${i + 1}/${count} done`);
  }

  await browser.close();
  console.log(`Screenshots done -> ${SHOT_DIR}`);

  const pptx = new pptxgen();
  pptx.defineLayout({ name: "CUSTOM_WIDE", width: SLIDE_W_IN, height: SLIDE_H_IN });
  pptx.layout = "CUSTOM_WIDE";
  const title = await (async () => {
    const m = fs.readFileSync(HTML, "utf8").match(/<title>([^<]*)<\/title>/i);
    return m ? m[1].trim() : "";
  })();
  if (title) pptx.title = title;

  const IN = SLIDE_W_IN / WIDTH; // inches per CSS px
  const PT = IN * 72; // points per CSS px
  let linkCount = 0;
  let textCount = 0;
  const pptSlides = [];
  shots.forEach((shot, i) => {
    const slide = pptx.addSlide();
    pptSlides.push(slide);
    if (slideNotes[i]) slide.addNotes(slideNotes[i]);
    if (args.editable) {
      const layout = slideLayouts[i];
      slide.background = { color: layout.background };
      for (const it of layout.items) {
        if (it.kind === "rect") {
          const round = it.radius >= 0.5;
          slide.addShape(round ? pptx.ShapeType.roundRect : pptx.ShapeType.rect, {
            x: it.x * IN, y: it.y * IN, w: it.w * IN, h: it.h * IN,
            rectRadius: round ? it.radius * IN : undefined,
            fill: it.fill ? { color: it.fill, transparency: it.transparency } : { type: "none" },
            line: it.line ? { color: it.line.color, width: it.line.width * PT, transparency: it.line.transparency } : { type: "none" },
          });
        } else if (it.kind === "line") {
          slide.addShape(pptx.ShapeType.line, {
            x: Math.min(it.x1, it.x2) * IN, y: Math.min(it.y1, it.y2) * IN,
            w: Math.abs(it.x2 - it.x1) * IN, h: Math.abs(it.y2 - it.y1) * IN,
            line: { color: it.color, width: it.width * PT, transparency: it.transparency },
          });
        } else if (it.kind === "image") {
          slide.addImage({
            path: it.file, x: it.x * IN, y: it.y * IN, w: it.w * IN, h: it.h * IN,
            altText: it.alt || " ",
            hyperlink: hyperlinkOf(it.link),
          });
          if (it.link) linkCount += 1;
        } else if (it.kind === "text") {
          // PowerPoint always underlines a linked run. When the whole box is one plain link,
          // link the box instead so the text keeps the page's look.
          const visible = it.runs.filter((r) => r.text.trim());
          const url = visible[0].options.hyperlink;
          const boxLink = url && visible.every((r) => r.options.hyperlink === url
            && !(r.options.underline && r.options.underline.style === "sng"));
          const runs = it.runs.map((r) => {
            const { fontSizePx, charSpacingPx, ...o } = r.options;
            if (boxLink) { delete o.hyperlink; delete o.underline; }
            if (o.hyperlink) o.hyperlink = hyperlinkOf(o.hyperlink);
            return { text: r.text, options: { ...o, fontSize: +(fontSizePx * PT).toFixed(1), charSpacing: charSpacingPx ? +(charSpacingPx * PT).toFixed(2) : undefined } };
          });
          linkCount += boxLink ? 1 : runs.filter((r) => r.options.hyperlink).length;
          // Google Slides always wraps text to its box, so a one-line box sized to Chromium's text breaks when
          // Slides draws it a hair wider. --nowrap-pad <fraction> widens one-line boxes on their free side.
          let { x, w } = it;
          const pad = !it.wrap && args["nowrap-pad"] ? w * Number(args["nowrap-pad"]) + 6 : 0;
          if (pad) {
            if (it.align === "right") x -= pad;
            else if (it.align === "center") x -= pad / 2;
            w += pad;
          }
          slide.addText(runs, {
            x: x * IN, y: it.y * IN, w: w * IN, h: it.h * IN,
            margin: 0, valign: "top", align: it.align, wrap: it.wrap, fit: "none",
            // Exact points by default. Google Slides draws line spacing as a multiple of the font's own
            // line height and loosens exact values, so --line-spacing relative writes that multiple instead.
            ...(args["line-spacing"] === "relative"
              ? { lineSpacingMultiple: +(it.lineHeightPx / it.naturalLineHeightPx).toFixed(2) }
              : { lineSpacing: +(it.lineHeightPx * PT).toFixed(1) }),
            isTextBox: true,
            // pptxgenjs writes a box link but never registers its target; fixBoxLinks() does,
            // reading the URL back from the tooltip.
            hyperlink: boxLink ? hyperlinkOf(url, url) : undefined,
          });
          textCount += 1;
        }
      }
      return;
    }
    slide.addImage({ path: shot, x: 0, y: 0, w: SLIDE_W_IN, h: SLIDE_H_IN });
    for (const l of slideLinks[i]) {
      slide.addText(" ", {
        x: (l.x / WIDTH) * 13.333,
        y: (l.y / HEIGHT) * 7.5,
        w: (l.w / WIDTH) * 13.333,
        h: (l.h / HEIGHT) * 7.5,
        hyperlink: l.slide ? { slide: l.slide } : { url: l.url },
        fill: { color: "FFFFFF", transparency: 100 },
        line: { color: "FFFFFF", transparency: 100 },
      });
      linkCount += 1;
    }
  });
  if (args.editable) console.log(`Editable: ${textCount} text boxes, ${linkCount} links.`);
  else if (args.links) console.log(`Added ${linkCount} link hotspots.`);
  let videoCount = 0;
  slideVideos.forEach((vids, i) => {
    for (const v of vids) {
      const file = path.resolve(path.dirname(HTML), v.file);
      if (!fs.existsSync(file)) {
        console.warn(`Video not found, skipped: ${file}`);
        continue;
      }
      const media = {
        type: "video",
        path: file,
        x: (v.x / WIDTH) * 13.333,
        y: (v.y / HEIGHT) * 7.5,
        w: (v.w / WIDTH) * 13.333,
        h: (v.h / HEIGHT) * 7.5,
      };
      if (v.cover) {
        const coverFile = path.resolve(path.dirname(HTML), v.cover);
        if (fs.existsSync(coverFile)) {
          const ext = path.extname(coverFile).slice(1).toLowerCase() === "png" ? "png" : "jpeg";
          media.cover = `data:image/${ext};base64,${fs.readFileSync(coverFile).toString("base64")}`;
        }
      }
      pptSlides[i].addMedia(media);
      videoCount += 1;
    }
  });
  if (args.videos) console.log(`Embedded ${videoCount} videos.`);

  await pptx.writeFile({ fileName: OUT });
  if (args.editable) await fixBoxLinks(OUT);

  if (!args.keepShots) fs.rmSync(SHOT_DIR, { recursive: true, force: true });

  const sizeMB = (fs.statSync(OUT).size / (1024 * 1024)).toFixed(1);
  console.log(`\nDone. ${count} slides -> ${OUT} (${sizeMB} MB)`);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
