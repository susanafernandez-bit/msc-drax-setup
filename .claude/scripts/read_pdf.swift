import PDFKit
import Foundation

let path = CommandLine.arguments[1]
guard let doc = PDFDocument(url: URL(fileURLWithPath: path)) else { print("FAIL load"); exit(1) }
let firstPage = CommandLine.arguments.count > 2 ? Int(CommandLine.arguments[2])! - 1 : 0
let lastPage = CommandLine.arguments.count > 3 ? Int(CommandLine.arguments[3])! - 1 : Int(doc.pageCount) - 1
for i in firstPage...lastPage {
    if let page = doc.page(at: i) {
        print("===== PAGE \(i+1) =====")
        print(page.string ?? "")
    }
}
