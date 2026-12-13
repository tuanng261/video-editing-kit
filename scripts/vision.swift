// vision.swift: finds faces and cuts people out of pictures with Apple's Vision framework (macOS 12 or newer).
// Nothing leaves the machine: Vision runs on the device.
//
//   vision faces <picture> [<picture> ...]        one JSON line per picture: {"file":..., "faces":[{"x","y","w","h"}]}
//                                                 boxes are fractions of the picture, origin top left, largest face first
//   vision matte <in folder> <out folder> [fast|balanced|accurate]
//                                                 one grey PNG per picture: white = person, black = everything else
import AppKit
import CoreImage
import Foundation
import Vision

func cgImage(_ path: String) -> CGImage? {
    guard let src = CGImageSourceCreateWithURL(URL(fileURLWithPath: path) as CFURL, nil) else { return nil }
    return CGImageSourceCreateImageAtIndex(src, 0, nil)
}

let args = CommandLine.arguments
guard args.count >= 3 else {
    FileHandle.standardError.write("usage: vision faces <picture>... | vision matte <in> <out> [fast|balanced|accurate]\n".data(using: .utf8)!)
    exit(2)
}

if args[1] == "faces" {
    for path in args[2...] {
        var faces: [[String: Double]] = []
        if let img = cgImage(path) {
            let req = VNDetectFaceRectanglesRequest()
            try? VNImageRequestHandler(cgImage: img, options: [:]).perform([req])
            let found = (req.results ?? []).sorted { $0.boundingBox.width * $0.boundingBox.height > $1.boundingBox.width * $1.boundingBox.height }
            for f in found {
                let b = f.boundingBox                       // Vision's origin is bottom left
                faces.append(["x": Double(b.minX), "y": Double(1 - b.maxY), "w": Double(b.width), "h": Double(b.height)])
            }
        }
        let line = try! JSONSerialization.data(withJSONObject: ["file": path, "faces": faces], options: [.sortedKeys])
        print(String(data: line, encoding: .utf8)!)
    }
} else if args[1] == "matte" {
    guard args.count >= 4 else { exit(2) }
    let inDir = args[2], outDir = args[3]
    let level = args.count > 4 ? args[4] : "accurate"
    try? FileManager.default.createDirectory(atPath: outDir, withIntermediateDirectories: true)
    let ctx = CIContext()
    let grey = CGColorSpace(name: CGColorSpace.linearGray)!
    let names = ((try? FileManager.default.contentsOfDirectory(atPath: inDir)) ?? []).filter { $0.hasSuffix(".jpg") || $0.hasSuffix(".png") }.sorted()
    let req = VNGeneratePersonSegmentationRequest()
    req.qualityLevel = level == "fast" ? .fast : (level == "balanced" ? .balanced : .accurate)
    req.outputPixelFormat = kCVPixelFormatType_OneComponent8
    var done = 0
    for name in names {
        autoreleasepool {
            let out = outDir + "/" + (name as NSString).deletingPathExtension + ".png"
            if FileManager.default.fileExists(atPath: out) { done += 1; return }
            guard let img = cgImage(inDir + "/" + name) else { return }
            try? VNImageRequestHandler(cgImage: img, options: [:]).perform([req])
            guard let buf = req.results?.first?.pixelBuffer else { return }
            let mask = CIImage(cvPixelBuffer: buf)
            try? ctx.writePNGRepresentation(of: mask, to: URL(fileURLWithPath: out), format: .L8, colorSpace: grey)
            done += 1
        }
    }
    print("{\"mattes\": \(done), \"of\": \(names.count)}")
} else {
    exit(2)
}
