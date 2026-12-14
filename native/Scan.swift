// Perform OCR locally using the macOS Vision framework. Coordinates start at the top left.
import Foundation
import Vision

struct Line: Encodable {
    let text: String
    let confidence: Float
    let box: [CGFloat]
}
do {
    guard CommandLine.arguments.count == 2 else { throw CocoaError(.fileReadInvalidFileName) }
    let url = URL(fileURLWithPath: CommandLine.arguments[1])
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.usesLanguageCorrection = false
    let supported = try request.supportedRecognitionLanguages()
    let languages = ["ko-KR", "en-US"].filter { supported.contains($0) }
    if !languages.isEmpty { request.recognitionLanguages = languages }
    try VNImageRequestHandler(url: url, options: [:]).perform([request])
    let lines: [Line] = (request.results ?? []).compactMap { item in
        guard let top = item.topCandidates(1).first else { return nil }
        let r = item.boundingBox
        return Line(text: top.string, confidence: top.confidence,
                    box: [r.minX, 1 - r.maxY, r.maxX, 1 - r.minY])
    }
    FileHandle.standardOutput.write(try JSONEncoder().encode(lines))
} catch {
    FileHandle.standardError.write(Data((error.localizedDescription + "\n").utf8))
    exit(1)
}
