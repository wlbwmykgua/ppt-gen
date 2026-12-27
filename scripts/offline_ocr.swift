import AppKit
import Foundation
import Vision

guard CommandLine.arguments.count == 2 else {
    fputs("usage: offline_ocr.swift /absolute/image.png\n", stderr)
    exit(2)
}

let path = CommandLine.arguments[1]
guard let image = NSImage(contentsOfFile: path),
      let data = image.tiffRepresentation,
      let bitmap = NSBitmapImageRep(data: data),
      let cgImage = bitmap.cgImage else {
    fputs("cannot decode image: \(path)\n", stderr)
    exit(1)
}

let request = VNRecognizeTextRequest()
request.recognitionLevel = .accurate
request.usesLanguageCorrection = true
if #available(macOS 13.0, *) {
    request.automaticallyDetectsLanguage = true
}

do {
    try VNImageRequestHandler(cgImage: cgImage, options: [:]).perform([request])
    let observations = request.results ?? []
    let ordered = observations.sorted {
        let yDifference = abs($0.boundingBox.midY - $1.boundingBox.midY)
        if yDifference > 0.02 { return $0.boundingBox.midY > $1.boundingBox.midY }
        return $0.boundingBox.minX < $1.boundingBox.minX
    }
    let lines = ordered.compactMap { $0.topCandidates(1).first?.string }
    let blocks: [[String: Any]] = ordered.compactMap { observation in
        guard let candidate = observation.topCandidates(1).first else { return nil }
        let box = observation.boundingBox
        let bounds = CGRect(x: 0, y: 0, width: cgImage.width, height: cgImage.height)
        let px = VNImageRectForNormalizedRect(box, cgImage.width, cgImage.height)
            .integral.intersection(bounds)
        guard !px.isEmpty else { return nil }
        return ["text": candidate.string, "confidence": candidate.confidence,
                "box_px": [Int(px.minX), cgImage.height - Int(px.maxY), Int(px.width), Int(px.height)],
                "box_normalized_bottom_left": [box.minX, box.minY, box.width, box.height]]
    }
    // A Chinese sentence sometimes loses ÷. Read a few simple equations in
    // isolation, using only Vision's own boxes; never feed it expected copy.
    let equation = try NSRegularExpression(pattern: #"[0-9][0-9 \t.,+÷×/−*-]*=\s*[+\-−]?\s*[0-9]+(?:\.[0-9]+)?"#)
    var checks: [[String: Any]] = []
    var symbols: [[String: Any]] = []
    var remaining = 3
    for obs in ordered where remaining > 0 {
        guard let t = obs.topCandidates(1).first, t.string.contains("=") else { continue }
        let s = t.string
        // Keep positions only; an isolated number-less operator is often
        // unreadable in a second OCR pass. Do not infer a replacement here.
        if symbols.count < 3, let r = s.range(of: #"(?<=[\p{Han}])[-一−](?=[\p{Han}])"#,options:.regularExpression),
           let b = try? t.boundingBox(for: r)?.boundingBox {
            symbols.append(["line":s,"index":s.distance(from:s.startIndex,to:r.lowerBound),
                            "box":[b.minX,b.minY,b.width,b.height]])
        }
        guard let m = equation.firstMatch(in: s, range: NSRange(s.startIndex..., in: s)),
              let r = Range(m.range, in: s), let b = try? t.boundingBox(for: r)?.boundingBox else { continue }
        remaining -= 1
        let local = VNRecognizeTextRequest()
        local.recognitionLevel = .accurate
        local.recognitionLanguages = ["en-US"]
        local.usesLanguageCorrection = false
        // Extra horizontal padding can turn a neighbouring unit into a digit.
        let area = b.insetBy(dx: 0, dy: -0.24*b.height)
        local.regionOfInterest = area.intersection(CGRect(x:0,y:0,width:1,height:1))
        do {
            try VNImageRequestHandler(cgImage: cgImage, options: [:]).perform([local])
            if let result = local.results, result.count == 1, let reading = result[0].topCandidates(1).first {
                checks.append(["line":s,"original":String(s[r]),"local":reading.string,
                               "box_normalized_bottom_left":[b.minX,b.minY,b.width,b.height]])
            }
        } catch { continue } // The primary OCR result remains authoritative.
    }
    let payload: [String: Any] = ["backend": "apple-vision-offline", "lines": lines, "blocks": blocks, "equations": checks, "symbols":symbols]
    let encoded = try JSONSerialization.data(withJSONObject: payload, options: [.prettyPrinted])
    FileHandle.standardOutput.write(encoded)
    FileHandle.standardOutput.write(Data("\n".utf8))
} catch {
    fputs("offline OCR failed: \(error)\n", stderr)
    exit(1)
}
