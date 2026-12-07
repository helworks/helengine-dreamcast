namespace helengine.dreamcast.builder.tests;

/// <summary>Owns one stable Physics regression fixture directory beneath the explicitly selected platform test output root.</summary>
internal sealed class DreamcastPhysicsTestDirectory : IDisposable {
    /// <summary>Gets the isolated directory owned by the current regression case.</summary>
    public string Path { get; }

    /// <summary>Creates a case-specific fixture under the required platform output root without using the system temporary directory.</summary>
    /// <param name="caseName">Stable test case identifier.</param>
    public DreamcastPhysicsTestDirectory(string caseName) {
        string root = Environment.GetEnvironmentVariable("HELENGINE_DC_TEST_OUTPUT_ROOT");
        if (string.IsNullOrWhiteSpace(root)) {
            throw new InvalidOperationException("Set HELENGINE_DC_TEST_OUTPUT_ROOT to the stable Dreamcast test output directory.");
        }
        if (string.IsNullOrWhiteSpace(caseName) || caseName.Any(value => !char.IsAsciiLetterOrDigit(value) && value != '.' && value != '-')) {
            throw new ArgumentException("A stable alphanumeric test case identifier is required.", nameof(caseName));
        }
        Path = System.IO.Path.Combine(System.IO.Path.GetFullPath(root), "physics-" + caseName);
        Directory.CreateDirectory(Path);
    }

    /// <summary>Removes only the fixture directory owned by this completed test case.</summary>
    public void Dispose() {
        if (Directory.Exists(Path)) {
            Directory.Delete(Path, true);
        }
    }
}
