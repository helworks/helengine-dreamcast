using helengine.baseplatform.Requests;
using helengine.dreamcast.builder;
namespace helengine.dreamcast.builder.tests;

/// <summary>Regressions for genuine bounded multi-mesh and material texture submission.</summary>
public sealed class DreamcastBoundedFrameTextureTests {
    [Fact]
    public void BuildFixtureMatchesItsRequestNumericPolicy() {
        string root = Path.Combine(Path.GetTempPath(), "helengine-dc-policy-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(root);
        try {
            var factory = typeof(DreamcastBuildFailureTests).GetMethod("CreateRequest",
                System.Reflection.BindingFlags.Static | System.Reflection.BindingFlags.NonPublic)!;
            var request = (PlatformBuildRequest)factory.Invoke(null, new object[] {root, null, false})!;
            using var stream = File.OpenRead(Path.Combine(request.WorkingRoot, "package-source", "cooked", "scenes", "startup.hasset"));
            Assert.IsType<helengine.SceneAsset>(helengine.PackagedAssetBinarySerializer.Deserialize(stream, request.NumericPolicy));
        } finally { Directory.Delete(root, recursive: true); }
    }

    [Fact]
    public void CookPreservesCookedTextureDependency() {
        var fields = new Dictionary<string,string> {
            [DreamcastMaterialSchemaIds.BaseColorFieldId] = "#FFFFFFFF",
            [DreamcastMaterialSchemaIds.TextureRelativePathFieldId] = "cooked/textures/filesystem/cube.dctex"
        };
        var request = new PlatformMaterialCookRequest("material", "materials/cube", "dc", "release", "dc-standard",
            DreamcastMaterialSchemaIds.StandardSchemaId, fields, numericPolicy: helengine.NumericPrecisionPolicy.Default);
        var result = new DreamcastMaterialCooker().Cook(request);
        var cooked = Assert.IsType<helengine.PlatformMaterialAsset>(helengine.files.AssetSerializer.DeserializeFromBytes(result.CookedMaterialBytes));
        Assert.Equal("cooked/textures/filesystem/cube.dctex", cooked.TextureRelativePath);
    }
}
