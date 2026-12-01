// pdf_extract.js: dump what pdf2md.py needs from a PDF, as tab-separated rows.
//   mutool run pdf_extract.js <file.pdf> [first-page [last-page]]
// Rows (page numbers are 1-based, coordinates are PDF points, y grows down):
//   O <depth> <page> <y> <title>           outline entry (y = -1 when unknown)
//   P <page> <width> <height>              page start
//   G <kind> <x0> <y0> <x1> <y1> <colour>  graphics: F fill, S stroke, I image
//   L <x0> <y0> <x1> <y1> <dirx> <diry>    text line start
//   K <x0> <y0> <x1> <y1> <uri>            an external link annotation
//   J <x0> <y0> <x1> <y1> <page> <y> <name> an internal link (GoTo): its
//                                          destination page (-1 when the PDF's
//                                          named destination is missing), y
//                                          (-1 unknown), and the destination's
//                                          name ("listing.12", "section.3")
//   S <font> <flags> <size> <baseline> <json text> <x positions>
//                                          a run of one font on that line;
//                                          flags: m mono, b bold, i italic;
//                                          one x per character plus the end x,
//                                          in tenths of a point
// Text comes from MuPDF's structured-text device (ligatures already expanded,
// one line per baseline run), graphics from a device that records only the
// bounding box of every painted path and image: that is what tells a figure's
// labels from body text, a table's rules from a footnote rule, and a listing's
// frame from a diagram.
var doc = Document.openDocument(scriptArgs[0]);
var total = doc.countPages();
var first = scriptArgs.length > 1 ? parseInt(scriptArgs[1]) : 1;
var last = scriptArgs.length > 2 ? parseInt(scriptArgs[2]) : total;
function f1(v) { return (Math.round(v * 10) / 10).toString(); }
function rect(b) { return f1(b[0]) + "\t" + f1(b[1]) + "\t" + f1(b[2]) + "\t" + f1(b[3]); }
function bnd(path, stroke, ctm) {
  try { return path.getBounds(stroke, ctm); } catch (e) { return path.bound(stroke, ctm); }
}
function imgb(ctm) {
  var xs = [ctm[4], ctm[4] + ctm[0], ctm[4] + ctm[2], ctm[4] + ctm[0] + ctm[2]];
  var ys = [ctm[5], ctm[5] + ctm[1], ctm[5] + ctm[3], ctm[5] + ctm[1] + ctm[3]];
  return [Math.min.apply(null, xs), Math.min.apply(null, ys), Math.max.apply(null, xs), Math.max.apply(null, ys)];
}
function dest(it) {
  var p = -1, y = -1;
  try {
    var d = doc.resolveLinkDestination(it.uri);
    if (d && typeof d.page === "number") { p = d.page; if (typeof d.y === "number" && !isNaN(d.y)) y = d.y; }
  } catch (e) {
    try { var l = doc.resolveLink(it.uri); p = (typeof l === "number") ? l : (l && l.page); } catch (e2) { p = -1; }
  }
  return [p, y];
}
function walk(items, d) {
  for (var i = 0; i < items.length; i++) {
    var it = items[i], pd = dest(it);
    print("O\t" + d + "\t" + (pd[0] + 1) + "\t" + f1(pd[1]) + "\t" + (it.title || "").replace(/\s+/g, " "));
    if (it.down) walk(it.down, d + 1);
  }
}
if (first === 1) { var ol = null; try { ol = doc.loadOutline(); } catch (e) { ol = null; } if (ol) walk(ol, 0); }
var dev = {
  fillPath: function (path, evenOdd, ctm, cs, color, alpha) {
    print("G\tF\t" + rect(bnd(path, null, ctm)) + "\t" + (color ? color.join(",") : ""));
  },
  strokePath: function (path, stroke, ctm, cs, color, alpha) {
    print("G\tS\t" + rect(bnd(path, stroke, ctm)) + "\t" + (color ? color.join(",") : ""));
  },
  fillImage: function (image, ctm, alpha) { print("G\tI\t" + rect(imgb(ctm)) + "\t"); },
  fillImageMask: function (image, ctm, cs, color, alpha) { print("G\tI\t" + rect(imgb(ctm)) + "\t"); }
};
var fontflags = {};
function flags(font) {
  var n = font.getName();
  if (!(n in fontflags)) {
    var s = "";
    try { if (font.isMono()) s += "m"; } catch (e) {}
    try { if (font.isBold()) s += "b"; } catch (e) {}
    try { if (font.isItalic()) s += "i"; } catch (e) {}
    fontflags[n] = s;
  }
  return fontflags[n];
}
for (var pn = first; pn <= last && pn <= total; pn++) {
  var page = doc.loadPage(pn - 1);
  var b = page.getBounds ? page.getBounds() : page.bound();
  print("P\t" + pn + "\t" + f1(b[2] - b[0]) + "\t" + f1(b[3] - b[1]));
  try { page.run(dev, Matrix.identity); } catch (e) {}
  try {
    var links = page.getLinks();
    for (var li = 0; li < links.length; li++) {
      var lk = links[li], lu = lk.getURI ? lk.getURI() : lk.uri;
      if (lu && /^[a-z][a-z0-9+.-]*:/i.test(lu) && !/^#/.test(lu))
        print("K\t" + rect(lk.getBounds ? lk.getBounds() : lk.bounds) + "\t" + lu.replace(/\s+/g, ""));
      else if (lu && /^#/.test(lu)) {
        var jp = -1, jy = -1;
        try {
          var jd = doc.resolveLinkDestination(lu);
          if (jd && typeof jd.page === "number" && jd.page >= 0) {
            jp = jd.page + 1;
            if (typeof jd.y === "number" && !isNaN(jd.y)) jy = jd.y;
          }
        } catch (e) {}
        var nm = (lu.match(/nameddest=([^&]*)/) || [])[1] || "";
        print("J\t" + rect(lk.getBounds ? lk.getBounds() : lk.bounds) + "\t" + jp + "\t" + f1(jy) + "\t" + nm);
      }
    }
  } catch (e) {}
  var st;
  try { st = page.toStructuredText("preserve-whitespace"); } catch (e) { continue; }
  var cur = null;
  var flush = function () {
    if (cur) {
      cur.xs.push(Math.round(cur.endx * 10));
      print("S\t" + cur.font + "\t" + cur.flags + "\t" + f1(cur.size) + "\t" + f1(cur.y) + "\t" + JSON.stringify(cur.text) + "\t" + cur.xs.join(","));
    }
    cur = null;
  };
  st.walk({
    beginLine: function (bb, wmode, dir) {
      flush();
      print("L\t" + rect(bb) + "\t" + f1(dir[0]) + "\t" + f1(dir[1]));
    },
    endLine: function () { flush(); },
    onChar: function (c, origin, font, size, quad) {
      var name = font.getName(), y = origin[1];
      if (!cur || cur.font !== name || Math.abs(cur.size - size) > 0.05 || Math.abs(cur.y - y) > 0.3) {
        flush();
        cur = { font: name, flags: flags(font), size: size, y: y, text: "", xs: [], endx: 0 };
      }
      cur.text += c;
      cur.xs.push(Math.round(quad[0] * 10));
      cur.endx = quad[2];
    }
  });
  flush();
}
