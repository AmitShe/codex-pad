import AppKit

// Draw a macOS app icon at each native resolution.
func color(_ hex: UInt32) -> NSColor {
  NSColor(
    srgbRed: CGFloat((hex >> 16) & 255) / 255,
    green: CGFloat((hex >> 8) & 255) / 255,
    blue: CGFloat(hex & 255) / 255,
    alpha: 1)
}

func rounded(_ rect: NSRect, radius: CGFloat, top: UInt32, bottom: UInt32, border: UInt32? = nil) {
  let path = NSBezierPath(roundedRect: rect, xRadius: radius, yRadius: radius)
  NSGradient(starting: color(bottom), ending: color(top))?.draw(in: path, angle: 90)
  if let border = border {
    color(border).setStroke()
    path.lineWidth = 4
    path.stroke()
  }
}

func drawIcon() {
  rounded(
    NSRect(x: 80, y: 72, width: 864, height: 864), radius: 194,
    top: 0x11131c, bottom: 0x30394d, border: 0x546179)
  // Graphite enclosure, with a raised front surface and illuminated keys.
  rounded(
    NSRect(x: 129, y: 308, width: 766, height: 365), radius: 88,
    top: 0x11151c, bottom: 0x090b10)
  rounded(
    NSRect(x: 129, y: 338, width: 766, height: 365), radius: 88,
    top: 0x414a5a, bottom: 0x171c26, border: 0x6d798b)
  let dial = NSRect(x: 178, y: 435, width: 159, height: 159)
  let rim = NSBezierPath(ovalIn: dial)
  NSGradient(starting: color(0x858fa0), ending: color(0x242a36))?.draw(in: rim, angle: 90)
  let dialFace = NSBezierPath(ovalIn: dial.insetBy(dx: 8, dy: 8))
  NSGradient(starting: color(0x151922), ending: color(0x566174))?.draw(in: dialFace, angle: 90)
  let mark = NSBezierPath()
  mark.move(to: NSPoint(x: 259, y: 572))
  mark.line(to: NSPoint(x: 259, y: 546))
  mark.lineWidth = 11
  mark.lineCapStyle = .round
  color(0xe6edf6).setStroke()
  mark.stroke()
  let keys: [(CGFloat, UInt32, UInt32, UInt32)] = [
    (365, 0x92ffbc, 0x15994e, 0x96ffb5),
    (534, 0x9cdcff, 0x2565db, 0x9cdcff),
    (703, 0xffd096, 0xe46d36, 0xffd09b),
  ]
  for (x, top, bottom, border) in keys {
    rounded(
      NSRect(x: x, y: 430, width: 142, height: 160), radius: 28,
      top: 0x171b25, bottom: 0x0b1017)
    rounded(
      NSRect(x: x + 4, y: 446, width: 134, height: 144), radius: 25,
      top: top, bottom: bottom, border: border)
  }
}

func png(pixels: Int) -> Data {
  let context = CGContext(
    data: nil, width: pixels, height: pixels, bitsPerComponent: 8, bytesPerRow: 0,
    space: CGColorSpace(name: CGColorSpace.sRGB)!,
    bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
  context.scaleBy(x: CGFloat(pixels) / 1024, y: CGFloat(pixels) / 1024)
  NSGraphicsContext.saveGraphicsState()
  NSGraphicsContext.current = NSGraphicsContext(cgContext: context, flipped: false)
  drawIcon()
  NSGraphicsContext.restoreGraphicsState()
  let image = NSBitmapImageRep(cgImage: context.makeImage()!)
  return image.representation(using: .png, properties: [:])!
}

func uint32(_ value: Int) -> Data {
  var number = UInt32(value).bigEndian
  return withUnsafeBytes(of: &number) { Data($0) }
}

// ICNS stores PNG representations in typed, length-prefixed chunks.
let representations = [
  ("icp4", 16), ("icp5", 32), ("icp6", 64), ("ic07", 128), ("ic08", 256),
  ("ic09", 512), ("ic10", 1024), ("ic11", 32), ("ic12", 64), ("ic13", 256),
  ("ic14", 512),
]
var chunks = Data()
for (type, pixels) in representations {
  let image = png(pixels: pixels)
  chunks.append(Data(type.utf8))
  chunks.append(uint32(image.count + 8))
  chunks.append(image)
}
var icon = Data("icns".utf8)
icon.append(uint32(chunks.count + 8))
icon.append(chunks)
try icon.write(to: URL(fileURLWithPath: CommandLine.arguments[1]))
