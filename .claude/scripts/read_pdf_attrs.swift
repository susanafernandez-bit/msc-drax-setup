// Extract text from a PDF with per-run colour and font info, so visually
// highlighted/selected elements (e.g. chosen QA ratings) are distinguishable
// from plain labels. Outputs runs sorted by reading order.
//
// Usage: swift read_pdf_attrs.swift <file.pdf> [firstPage] [lastPage]

import Foundation
import PDFKit
import AppKit

let args = CommandLine.arguments
guard args.count > 1 else {
    print("Usage: swift read_pdf_attrs.swift <file.pdf> [firstPage] [lastPage]")
    exit(1)
}

let path = args[1]
guard let doc = PDFDocument(url: URL(fileURLWithPath: path)) else {
    print("Could not open PDF: \(path)")
    exit(1)
}

let total = doc.pageCount
let first = args.count > 2 ? max(1, Int(args[2]) ?? 1) : 1
let last  = args.count > 3 ? min(total, Int(args[3]) ?? total) : total

func hexColor(_ c: NSColor) -> String {
    let c2 = c.usingColorSpace(.sRGB) ?? c
    return String(format: "#%02X%02X%02X", Int(c2.redComponent*255), Int(c2.greenComponent*255), Int(c2.blueComponent*255))
}

print("=== \(path) — \(total) pages, showing \(first) to \(last) ===\n")

for i in (first - 1)..<last {
    guard let page = doc.page(at: i) else { continue }
    print("--- page \(i + 1) ---")
    guard let attr = page.attributedString else {
        print("(no extractable text)")
        print("")
        continue
    }
    let full = attr.string as NSString
    var loc = 0
    while loc < full.length {
        let effRange = NSRangePointer.allocate(capacity: 1)
        defer { effRange.deallocate() }
        let attr0 = attr.attributes(at: loc, longestEffectiveRange: effRange, in: NSRange(location: loc, length: full.length - loc))
        let r = effRange.pointee
        let seg = full.substring(with: NSRange(location: r.location, length: r.length))
        let trimmed = seg.replacingOccurrences(of: "\n", with: "\\n")
        var parts: [String] = []
        if let font = attr0[NSAttributedString.Key.font] as? NSFont {
            parts.append("font=\(font.fontName),\(String(format: "%.0f", font.pointSize))")
        }
        if let col = attr0[NSAttributedString.Key.foregroundColor] as? NSColor {
            parts.append("fg=\(hexColor(col))")
        }
        if let bg = attr0[NSAttributedString.Key.backgroundColor] as? NSColor {
            parts.append("bg=\(hexColor(bg))")
        }
        let label = parts.isEmpty ? "(plain)" : parts.joined(separator: " ")
        print("[\(label)] \(trimmed)")
        loc = r.location + r.length
    }
    print("")
}
