export function imageSize(bytes, mime) {
  if (
    mime === 'image/png' &&
    bytes.length >= 24 &&
    bytes.subarray(12, 16).toString() === 'IHDR'
  )
    return [bytes.readUInt32BE(16), bytes.readUInt32BE(20)]
  if (mime === 'image/jpeg') {
    let offset = 2
    while (offset + 4 < bytes.length) {
      if (bytes[offset] !== 255) return null
      const marker = bytes[offset + 1]
      if (marker === 255) {
        offset++
        continue
      }
      if (marker === 217 || marker === 218) break
      const length = bytes.readUInt16BE(offset + 2)
      if (length < 2 || offset + 2 + length > bytes.length) return null
      if (
        [
          192, 193, 194, 195, 197, 198, 199, 201, 202, 203, 205, 206, 207
        ].includes(marker) &&
        length >= 7
      )
        return [bytes.readUInt16BE(offset + 7), bytes.readUInt16BE(offset + 5)]
      offset += 2 + length
    }
  }
  if (mime === 'image/webp' && bytes.length >= 30) {
    const kind = bytes.subarray(12, 16).toString()
    if (kind === 'VP8X')
      return [1 + bytes.readUIntLE(24, 3), 1 + bytes.readUIntLE(27, 3)]
    if (
      kind === 'VP8 ' &&
      bytes.subarray(23, 26).equals(Buffer.from([157, 1, 42]))
    )
      return [bytes.readUInt16LE(26) & 16383, bytes.readUInt16LE(28) & 16383]
    if (kind === 'VP8L' && bytes[20] === 47)
      return [
        1 + (((bytes[22] & 63) << 8) | bytes[21]),
        1 + (((bytes[24] & 15) << 10) | (bytes[23] << 2) | (bytes[22] >> 6))
      ]
  }
  return null
}
