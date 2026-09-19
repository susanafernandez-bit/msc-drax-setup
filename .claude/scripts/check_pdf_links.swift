// Report every link in a PDF: external URLs, and internal section jumps with
// the page each one lands on. Use after html_to_pdf.sh to confirm the links
// survived, and to catch absolute file:// paths accidentally baked in.
//
// Usage:  swift check_pdf_links.swift file.pdf
//   (or compile once: swiftc -O check_pdf_links.swift -o check_pdf_links)

import PDFKit
import Foundation

guard CommandLine.arguments.count > 1 else {
    print("usage: check_pdf_links.swift <file.pdf>"); exit(1)
}
let path = CommandLine.arguments[1]
guard let doc = PDFDocument(url: URL(fileURLWithPath: path)) else {
    print("cannot open \(path)"); exit(1)
}

print("FILE: \((path as NSString).lastPathComponent)   pages: \(doc.pageCount)")
var external = 0, jumps = 0, warnings: [String] = []

for i in 0..<doc.pageCount {
    guard let page = doc.page(at: i) else { continue }
    for a in page.annotations {
        if let url = a.url {
            external += 1
            print("  p\(i + 1)  URL  -> \(url.absoluteString)")
            if url.isFileURL {
                warnings.append("p\(i + 1) points at a local file path: \(url.path)")
            }
        } else if let dest = a.destination, let dp = dest.page {
            jumps += 1
            print("  p\(i + 1)  jump -> page \(doc.index(for: dp) + 1)")
        } else if let goto = a.action as? PDFActionGoTo, let dp = goto.destination.page {
            jumps += 1
            print("  p\(i + 1)  jump -> page \(doc.index(for: dp) + 1)")
        }
    }
}

print("\nexternal URLs: \(external)   internal jumps: \(jumps)")

// Drive's preview only follows /GoTo actions, not Chrome's named-destination
// tree. No /GoTo means the contents list will look dead in Drive.
if let raw = try? Data(contentsOf: URL(fileURLWithPath: path)),
   raw.range(of: "/GoTo".data(using: .ascii)!) == nil {
    warnings.append("no /GoTo actions - section links will not work in Google Drive's viewer; re-save with PDFKit")
}

if warnings.isEmpty {
    print("no problems found")
} else {
    print("\nWARNINGS")
    for w in warnings { print("  - \(w)") }
}
