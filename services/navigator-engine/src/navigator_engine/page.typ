// The layout of an approved page. page_pdf.py hands over the page as data, in page.json.
// Text is placed with text(), which draws it as it is. Never use eval() or markup on it.

#let page-data = json("page.json")
#let ink = rgb("#0f172a")
#let soft = rgb("#475569")
#let line-color = rgb("#cbd5e1")

#set document(title: page-data.title, author: "NorthStar Intelligence")
#set text(size: 10.5pt, fill: ink, lang: "en", region: "ca")
#set par(leading: 0.68em, spacing: 1em)
#set page(
  paper: "us-letter",
  margin: (x: 1in, top: 0.9in, bottom: 0.95in),
  footer: context {
    set text(size: 8.5pt, fill: soft)
    text(page-data.footer)
    h(1fr)
    [Page #counter(page).display() of #counter(page).final().first()]
  },
)
#show title: set text(size: 18pt)
#show title: set block(below: 1em)
#show heading: set block(above: 1.5em, below: 0.7em)
#show heading.where(level: 1): set text(size: 14pt)
#show heading.where(level: 2): set text(size: 12pt)
#show heading.where(level: 3): set text(size: 10.5pt)
#show link: it => text(fill: rgb("#1d4ed8"), underline(it))

#let inline(node) = {
  if node.type == "hardBreak" { linebreak() }
  else if node.type == "source" { h(1.5pt, weak: true) + text(size: 8.5pt, fill: soft, "[" + str(node.number) + "]") }
  else {
    let out = text(node.text)
    if "bold" in node.marks { out = strong(out) }
    if "italic" in node.marks { out = emph(out) }
    if "strike" in node.marks { out = strike(out) }
    if "link" in node.marks { out = link(node.marks.link, out) }
    out
  }
}

#let blocks(nodes) = {
  for node in nodes {
    if node.type == "paragraph" {
      if node.content.len() > 0 { par(node.content.map(inline).join()) }
    } else if node.type == "heading" {
      if node.content.len() > 0 { heading(level: node.level, node.content.map(inline).join()) }
    } else if node.type == "bulletList" {
      list(..node.content.map(item => blocks(item.content)))
    } else if node.type == "orderedList" {
      enum(start: node.start, ..node.content.map(item => blocks(item.content)))
    } else if node.type == "blockquote" {
      quote(block: true, blocks(node.content))
    } else if node.type == "horizontalRule" {
      line(length: 100%, stroke: 0.6pt + line-color)
    } else if node.type == "table" and node.columns > 0 {
      let draw(c) = {
        let words = blocks(c.content)
        table.cell(
          x: c.x, y: c.y, colspan: c.wide, rowspan: c.tall,
          align: if c.number { right } else { left },
          if c.head { strong(words) } else { words },
        )
      }
      let top = node.cells.filter(c => node.titled and c.y == 0)
      let rest = node.cells.filter(c => not (node.titled and c.y == 0))
      set par(spacing: 0.6em)
      table(
        columns: node.columns,
        inset: (x: 7pt, y: 5pt),
        stroke: (x, y) => (bottom: 0.6pt + if node.titled and y == 0 { ink } else { line-color }),
        ..if top.len() > 0 { (table.header(..top.map(draw)),) },
        ..rest.map(draw),
      )
    } else if node.type in ("text", "source", "hardBreak") {
      inline(node)
    }
  }
}

#title(page-data.title)

#block(width: 100%, stroke: (y: 0.6pt + line-color), inset: (y: 9pt), {
  set text(size: 9pt, fill: soft)
  set par(spacing: 0.65em)
  for fact in page-data.facts { par(text(fact)) }
})

#if page-data.warnings.len() > 0 {
  block(width: 100%, stroke: 1pt + rgb("#b45309"), radius: 3pt, inset: 9pt, {
    for warning in page-data.warnings { par(strong(text(warning))) }
  })
}

#blocks(page-data.blocks)

#if page-data.documents.len() > 0 {
  heading(level: 1, "Sources")
  set text(size: 9pt)
  par("Written from " + page-data.documents.join(", ") + ".")
  if page-data.sources.len() > 0 {
    par("The numbers in the text lead to these passages:")
    columns(2, enum(numbering: "[1]", spacing: 0.6em,
      ..page-data.sources.map(s => text(s.doc + ", passage " + str(s.passage)))))
  }
}
