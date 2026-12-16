using helengine.dreamcast.builder;
using helengine.editor;

// Each independently seekable movie frame uses the builder's RGB565 codebook.
// A 256x128 image consists of the two top quadrants of a square PVR texture.
var format = new DreamcastTextureFormat("movie", 1, true, false, false);
var quantizer = new DreamcastTextureVectorQuantizer();
var input = Console.OpenStandardInput();
var output = Console.OpenStandardOutput();
var rgba = new byte[256 * 128 * 4];
var level = new byte[256 * 128 * 2];
int[] mapping = Enumerable.Range(0, 256 * 128)
    .Select(i => 2 * DreamcastPvrPixelCodec.TwiddledIndex(i % 256, i / 256, 256, 128)).ToArray();
while (input.Read(rgba, 0, 1) == 1) {
    input.ReadExactly(rgba.AsSpan(1));
    for (int i = 0; i < mapping.Length; i++) {
        ushort word = DreamcastPvrPixelCodec.EncodeWord(rgba, 4*i, 1);
        level[mapping[i]] = (byte)word;
        level[mapping[i]+1] = (byte)(word >> 8);
    }
    var coded = quantizer.Encode([level], 256, format);
    output.Write(coded.AsSpan(0, 2048 + 8192));
}
