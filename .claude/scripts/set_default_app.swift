#!/usr/bin/env swift
// Sets the default application for a file type (UTI) on macOS.
//
// Usage: swift set_default_app.swift <UTI> <bundle-id>
//   e.g. swift set_default_app.swift net.daringfireball.markdown com.microsoft.VSCode
//
// This is the same thing as Finder's "Get Info > Open with > Change All",
// done from the command line. Written because `duti` is not installed and
// there is no built-in macOS command for it.
//
// Find a UTI with:        mdls -name kMDItemContentType <file>
// Find a bundle id with:  osascript -e 'id of app "Visual Studio Code"'

import Foundation
import CoreServices

let args = CommandLine.arguments
guard args.count == 3 else {
    print("Usage: swift set_default_app.swift <UTI> <bundle-id>")
    exit(1)
}
let uti = args[1]
let bundleID = args[2]

let status = LSSetDefaultRoleHandlerForContentType(
    uti as CFString,
    .all,
    bundleID as CFString
)

if status == noErr {
    let current = LSCopyDefaultRoleHandlerForContentType(uti as CFString, .all)?
        .takeRetainedValue() as String? ?? "unknown"
    print("OK: \(uti) -> \(current)")
} else {
    print("FAILED: status \(status)")
    exit(1)
}
