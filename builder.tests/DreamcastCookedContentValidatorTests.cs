using helengine;
using helengine.dreamcast.builder;

namespace helengine.dreamcast.builder.tests;

/// <summary>Verifies build-time validation of staged cooked scene, model and material data.</summary>
public sealed class DreamcastCookedContentValidatorTests {
    /// <summary>Accepts the generated rigid-body, box and sphere components used by the curated physics scenes.</summary>
    [Theory]
    [InlineData("helengine.RigidBody3DComponent")]
    [InlineData("helengine.BoxCollider3DComponent")]
    [InlineData("helengine.SphereCollider3DComponent")]
    public void AcceptsCuratedPhysicsComponent(string componentType) {
        using DreamcastPhysicsTestDirectory temporary = new("accepted-" + componentType);
        Stage(temporary.Path, extraEntities: [DreamcastCookedTestContent.CreateEntity(3, true, [DreamcastCookedTestContent.CreateComponent(componentType)])]);
        Validate(temporary.Path);
    }

    /// <summary>Retains rejection of physics components outside the curated primitive-contact profile.</summary>
    [Theory]
    [InlineData("helengine.CapsuleCollider3DComponent")]
    [InlineData("helengine.StaticMeshCollider3DComponent")]
    public void RejectsUnqualifiedPhysicsComponent(string componentType) {
        using DreamcastPhysicsTestDirectory temporary = new("rejected-" + componentType);
        Stage(temporary.Path, extraEntities: [DreamcastCookedTestContent.CreateEntity(3, true, [DreamcastCookedTestContent.CreateComponent(componentType)])]);
        Assert.Throws<InvalidOperationException>(() => Validate(temporary.Path));
    }

    /// <summary>A staged package with one camera, one mesh, a bounded model and an opaque unlit material passes.</summary>
    [Fact]
    public void ValidStagedContentPasses() {
        using TemporaryDirectory temporary = new();
        DreamcastCookedTestContent.WriteValidPackage(temporary.Path);

        new DreamcastCookedContentValidator().Validate(temporary.Path, DreamcastCookedTestContent.ScenePath);
    }

    /// <summary>A genuine material texture must be staged and parse as DCTX before deployment.</summary>
    [Fact]
    public void AcceptsMaterialWithStagedCookedTexture() {
        using TemporaryDirectory temporary = new();
        var material = DreamcastCookedTestContent.CreateMaterial();
        material.TextureRelativePath = "cooked/textures/cube.dctex";
        Stage(temporary.Path, material: material);
        DreamcastCookedTestContent.WriteFile(temporary.Path, material.TextureRelativePath, CookTexture(8, 8));
        Validate(temporary.Path);
    }

    /// <summary>A missing binding cannot be silently replaced by an untextured material.</summary>
    [Fact]
    public void RejectsMissingCookedMaterialTexture() {
        using TemporaryDirectory temporary = new();
        var material = DreamcastCookedTestContent.CreateMaterial();
        material.TextureRelativePath = "cooked/textures/missing.dctex";
        Stage(temporary.Path, material: material);
        Assert.Throws<InvalidOperationException>(() => Validate(temporary.Path));
    }

    /// <summary>The startup contract matches the assembler's finite 32-drawable bound.</summary>
    [Theory]
    [InlineData(32, true)]
    [InlineData(33, false)]
    public void BoundedStartupMeshesMatchNativeCapacity(int count, bool valid) {
        using TemporaryDirectory temporary = new();
        var extra = Enumerable.Range(0, count - 1).Select(index =>
            DreamcastCookedTestContent.CreateEntity((uint)index + 3, true,
                [DreamcastCookedTestContent.CreateComponent("helengine.MeshComponent")])).ToArray();
        Stage(temporary.Path, extraEntities: extra);
        if (valid) Validate(temporary.Path);
        else Assert.Contains("32", Assert.Throws<InvalidOperationException>(() => Validate(temporary.Path)).Message);
    }

    /// <summary>Two enabled camera components are rejected with an identified cause.</summary>
    [Fact]
    public void RejectsTwoCameras() {
        using TemporaryDirectory temporary = new();
        Stage(temporary.Path, extraEntities: [DreamcastCookedTestContent.CreateEntity(3, true, [DreamcastCookedTestContent.CreateComponent(DreamcastCookedTestContent.CameraTypeId)])]);

        InvalidOperationException exception = Assert.Throws<InvalidOperationException>(() => Validate(temporary.Path));

        Assert.Contains("camera", exception.Message, StringComparison.OrdinalIgnoreCase);
        Assert.Contains("found 2", exception.Message, StringComparison.OrdinalIgnoreCase);
    }

    /// <summary>An engine component without a Dreamcast adapter that survives platform pruning is rejected by name.</summary>
    [Fact]
    public void RejectsUnsupportedEngineComponent() {
        using TemporaryDirectory temporary = new();
        Stage(temporary.Path, extraEntities: [DreamcastCookedTestContent.CreateEntity(3, true, [DreamcastCookedTestContent.CreateComponent("helengine.AudioSourceComponent")])]);

        InvalidOperationException exception = Assert.Throws<InvalidOperationException>(() => Validate(temporary.Path));

        Assert.Contains("helengine.AudioSourceComponent", exception.Message, StringComparison.Ordinal);
    }

    /// <summary>Authored text components are accepted alongside the required camera and mesh.</summary>
    [Fact]
    public void AcceptsTextComponent() {
        using TemporaryDirectory temporary = new();
        Stage(temporary.Path, extraEntities: [DreamcastCookedTestContent.CreateEntity(3, true, [DreamcastCookedTestContent.CreateComponent("helengine.TextComponent")])]);

        Validate(temporary.Path);
    }

    /// <summary>Authored rounded-rectangle components are accepted alongside the required camera and mesh.</summary>
    [Fact]
    public void AcceptsRoundedRectComponent() {
        using TemporaryDirectory temporary = new();
        Stage(temporary.Path, extraEntities: [DreamcastCookedTestContent.CreateEntity(3, true, [DreamcastCookedTestContent.CreateComponent("helengine.RoundedRectComponent")])]);

        Validate(temporary.Path);
    }

    /// <summary>Authored sprite components are accepted alongside the required camera and mesh.</summary>
    [Fact]
    public void AcceptsSpriteComponent() {
        using TemporaryDirectory temporary = new();
        Stage(temporary.Path, extraEntities: [DreamcastCookedTestContent.CreateEntity(3, true, [DreamcastCookedTestContent.CreateComponent("helengine.SpriteComponent")])]);

        Validate(temporary.Path);
    }

    /// <summary>Reference-canvas scaling remains active for authored screen-space sprites.</summary>
    [Fact]
    public void AcceptsViewportComponent() {
        using TemporaryDirectory temporary = new();
        Stage(temporary.Path, extraEntities: [DreamcastCookedTestContent.CreateEntity(3, true, [DreamcastCookedTestContent.CreateComponent("helengine.ViewportComponent")])]);

        Validate(temporary.Path);
    }

    /// <summary>Project code components run inside generated Core and are accepted.</summary>
    [Fact]
    public void AcceptsProjectCodeComponent() {
        using TemporaryDirectory temporary = new();
        Stage(temporary.Path, extraEntities: [DreamcastCookedTestContent.CreateEntity(3, true, [DreamcastCookedTestContent.CreateComponent("DemoDisc.rendering.CubeTestSpinComponent, DemoDisc")])]);

        Validate(temporary.Path);
    }

    /// <summary>A camera on a disabled entity does not count, so the scene has no usable camera.</summary>
    [Fact]
    public void RejectsDisabledCameraEntity() {
        using TemporaryDirectory temporary = new();
        Stage(temporary.Path, cameraEnabled: false);

        InvalidOperationException exception = Assert.Throws<InvalidOperationException>(() => Validate(temporary.Path));

        Assert.Contains("found 0", exception.Message, StringComparison.OrdinalIgnoreCase);
    }

    /// <summary>A model with no explicit submeshes (the engine's built-in cube form) is accepted as one implicit submesh.</summary>
    [Fact]
    public void AcceptsImplicitSingleSubmesh() {
        using TemporaryDirectory temporary = new();
        ModelAsset model = DreamcastCookedTestContent.CreateModel(8, 12);
        model.Submeshes = Array.Empty<ModelSubmeshAsset>();
        Stage(temporary.Path, model: model);

        Validate(temporary.Path);
    }

    /// <summary>Two explicit submeshes are rejected.</summary>
    [Fact]
    public void RejectsTwoSubmeshes() {
        using TemporaryDirectory temporary = new();
        ModelAsset model = DreamcastCookedTestContent.CreateModel(8, 12);
        model.Submeshes = [
            new ModelSubmeshAsset { MaterialSlotName = "A", IndexStart = 0, IndexCount = 18 },
            new ModelSubmeshAsset { MaterialSlotName = "B", IndexStart = 18, IndexCount = 18 }
        ];
        Stage(temporary.Path, model: model);

        InvalidOperationException exception = Assert.Throws<InvalidOperationException>(() => Validate(temporary.Path));

        Assert.Contains("at most one submesh", exception.Message, StringComparison.OrdinalIgnoreCase);
    }

    /// <summary>Position and triangle limits are enforced against the cooked model.</summary>
    [Theory]
    [InlineData(65, 1, "positions")]
    [InlineData(64, 129, "triangles")]
    public void RejectsOverLimitModel(int positionCount, int triangleCount, string fragment) {
        using TemporaryDirectory temporary = new();
        Stage(temporary.Path, model: DreamcastCookedTestContent.CreateModel(positionCount, triangleCount));

        InvalidOperationException exception = Assert.Throws<InvalidOperationException>(() => Validate(temporary.Path));

        Assert.Contains(fragment, exception.Message, StringComparison.OrdinalIgnoreCase);
    }

    /// <summary>CPU companions are raw serializer assets for software tracing, not Dreamcast raster meshes.</summary>
    [Fact]
    public void AcceptsCpuReadableSphereBeyondGpuLimits() {
        using TemporaryDirectory temporary = new();
        ModelAsset sphere = ModelUtils.GenerateSphereMesh(float3.Zero, float3.One);
        sphere.AuthoringAssetId = DreamcastCookedTestContent.CreateModel(3, 1).AuthoringAssetId;
        sphere.FormerAuthoringAssetIds = Array.Empty<string>();
        sphere.Submeshes = [new ModelSubmeshAsset { MaterialSlotName = "Surface", IndexStart = 0, IndexCount = sphere.Indices16.Length }];
        Assert.True(sphere.Positions.Length > 64);
        Assert.True(sphere.Indices16.Length / 3 > 128);
        StageCpuModel(temporary.Path, sphere);

        Validate(temporary.Path);
    }

    /// <summary>The CPU consumer supports separate material slots with complete non-overlapping index coverage.</summary>
    [Fact]
    public void AcceptsCpuReadableModelWithMultipleSubmeshes() {
        using TemporaryDirectory temporary = new();
        ModelAsset model = DreamcastCookedTestContent.CreateModel(482, 960);
        model.Submeshes = [
            new ModelSubmeshAsset { MaterialSlotName = "A", IndexStart = 0, IndexCount = 1440 },
            new ModelSubmeshAsset { MaterialSlotName = "B", IndexStart = 1440, IndexCount = 1440 }
        ];
        StageCpuModel(temporary.Path, model);

        Validate(temporary.Path);
    }

    /// <summary>A similarly named folder must not exempt a render model from the real native limits.</summary>
    [Fact]
    public void RejectsOverLimitModelOutsideCpuCompanionDirectory() {
        using TemporaryDirectory temporary = new();
        DreamcastCookedTestContent.WriteValidPackage(temporary.Path);
        DreamcastCookedTestContent.WriteFile(temporary.Path, "cooked/cpu-models-other/sphere.hasset",
            helengine.files.AssetSerializer.SerializeToBytes(DreamcastCookedTestContent.CreateModel(482, 960)));

        Assert.Contains("positions", Assert.Throws<InvalidOperationException>(() => Validate(temporary.Path)).Message);
    }

    /// <summary>CPU models retain index and finite-position validation despite having no raster cardinality cap.</summary>
    [Theory]
    [InlineData("index", "outside")]
    [InlineData("triangle", "triangles")]
    [InlineData("finite", "non-finite")]
    [InlineData("submesh-gap", "cover")]
    [InlineData("submesh-overlap", "overlap")]
    public void RejectsMalformedCpuReadableModel(string mutation, string fragment) {
        using TemporaryDirectory temporary = new();
        ModelAsset model = DreamcastCookedTestContent.CreateModel(8, 12);
        if (mutation == "index") model.Indices16[0] = 8;
        if (mutation == "triangle") model.Indices16 = [0, 1];
        if (mutation == "finite") model.Positions[0] = new float3(float.NaN, 0f, 0f);
        if (mutation == "submesh-gap") model.Submeshes[0].IndexCount = 33;
        if (mutation == "submesh-overlap") model.Submeshes = [
            new ModelSubmeshAsset { MaterialSlotName = "A", IndexStart = 0, IndexCount = 36 },
            new ModelSubmeshAsset { MaterialSlotName = "B", IndexStart = 0, IndexCount = 3 }
        ];
        StageCpuModel(temporary.Path, model);

        Assert.Contains(fragment, Assert.Throws<InvalidOperationException>(() => Validate(temporary.Path)).Message);
    }

    static void StageCpuModel(string root, ModelAsset model) {
        DreamcastCookedTestContent.WriteValidPackage(root);
        DreamcastCookedTestContent.WriteFile(root, "cooked/cpu-models/filesystem/sphere.hasset",
            helengine.files.AssetSerializer.SerializeToBytes(model));
    }

    /// <summary>Textured and non-opaque cooked materials are rejected.</summary>
    [Theory]
    [InlineData("alpha", "opaque")]
    [InlineData("texture", "texture")]
    public void RejectsUnsupportedMaterial(string mutation, string fragment) {
        using TemporaryDirectory temporary = new();
        PlatformMaterialAsset material = DreamcastCookedTestContent.CreateMaterial();
        if (mutation == "alpha") {
            material.BaseColorA = 254;
        } else {
            material.TextureRelativePath = "textures/cube.png";
        }
        Stage(temporary.Path, material: material);

        InvalidOperationException exception = Assert.Throws<InvalidOperationException>(() => Validate(temporary.Path));

        Assert.Contains(fragment, exception.Message, StringComparison.OrdinalIgnoreCase);
    }

    /// <summary>Lit materials are supported and the light components that drive them are allowed.</summary>
    [Fact]
    public void AcceptsLitMaterialAndLightComponents() {
        using TemporaryDirectory temporary = new();
        PlatformMaterialAsset material = DreamcastCookedTestContent.CreateMaterial();
        material.Lit = true;
        Stage(temporary.Path, material: material, extraEntities: [
            DreamcastCookedTestContent.CreateEntity(3, true, [DreamcastCookedTestContent.CreateComponent("helengine.DirectionalLightComponent")]),
            DreamcastCookedTestContent.CreateEntity(4, true, [DreamcastCookedTestContent.CreateComponent("helengine.AmbientLightComponent")])
        ]);

        Validate(temporary.Path);
    }

    /// <summary>A package whose model file is absent is rejected even though the scene still names it.</summary>
    [Fact]
    public void RejectsPackageWithoutModel() {
        using TemporaryDirectory temporary = new();
        DreamcastCookedTestContent.WriteValidPackage(temporary.Path);
        File.Delete(Path.Combine(temporary.Path, DreamcastCookedTestContent.ModelPath.Replace('/', Path.DirectorySeparatorChar)));

        InvalidOperationException exception = Assert.Throws<InvalidOperationException>(() => Validate(temporary.Path));

        Assert.Contains("no model", exception.Message, StringComparison.OrdinalIgnoreCase);
    }

    /// <summary>
    /// A staged Dreamcast cooked texture passes. Textures are the platform's own <c>dc-texture-v1</c> payloads,
    /// not serialized engine assets, so the validator has to recognize them by their own magic; handing one to
    /// the engine deserializer would fail every build that cooks a texture.
    /// </summary>
    [Fact]
    public void AcceptsAStagedCookedTexture() {
        using TemporaryDirectory temporary = new();
        DreamcastCookedTestContent.WriteValidPackage(temporary.Path);
        DreamcastCookedTestContent.WriteFile(temporary.Path, "textures/icon.dctex", CookTexture(12, 9));

        Validate(temporary.Path);
    }

    /// <summary>Counts palette RAM independently of VRAM and accepts exactly four full PAL8 banks.</summary>
    [Theory]
    [InlineData(4, true)]
    [InlineData(5, false)]
    public void EnforcesNativePaletteRamBudget(int count, bool accepted) {
        using TemporaryDirectory temporary = new();
        DreamcastCookedTestContent.WriteValidPackage(temporary.Path);
        using helengine.TextureAsset source = new() { Width = 8, Height = 8, ColorFormat = helengine.TextureAssetColorFormat.Rgba32, Colors = new byte[256], PaletteColors = new byte[0] };
        byte[] texture = new DreamcastTextureCooker().Cook(source, new helengine.editor.TextureAssetProcessorSettings { ColorFormatId = "DcPal8", AlphaPrecision = helengine.TextureAssetAlphaPrecision.A8 });
        for (int i = 0; i < count; i++) DreamcastCookedTestContent.WriteFile(temporary.Path, $"textures/palette{i}.dctex", texture);
        if (accepted) Validate(temporary.Path);
        else Assert.Contains("palette RAM", Assert.Throws<InvalidOperationException>(() => Validate(temporary.Path)).Message);
    }

    /// <summary>A packaged FontAsset and its matching builder-cooked atlas are accepted in staged content.</summary>
    [Fact]
    public void AcceptsStagedFontAssetAndCookedAtlas() {
        using TemporaryDirectory temporary = new();
        DreamcastCookedTestContent.WriteValidPackage(temporary.Path);
        const string atlasPath = "cooked/fonts/test.dctex";
        DreamcastCookedTestContent.WriteFile(temporary.Path, atlasPath, CookTexture(8, 8));
        DreamcastCookedTestContent.WriteFile(temporary.Path, "cooked/fonts/test.hefont", SerializeFont(atlasPath, 8, 8));

        Validate(temporary.Path);
    }

    /// <summary>A font whose serialized atlas dimensions disagree with its cooked texture is rejected before runtime.</summary>
    [Fact]
    public void RejectsStagedFontAssetWithMismatchedAtlasDimensions() {
        using TemporaryDirectory temporary = new();
        DreamcastCookedTestContent.WriteValidPackage(temporary.Path);
        const string atlasPath = "cooked/fonts/test.dctex";
        DreamcastCookedTestContent.WriteFile(temporary.Path, atlasPath, CookTexture(8, 8));
        DreamcastCookedTestContent.WriteFile(temporary.Path, "cooked/fonts/test.hefont", SerializeFont(atlasPath, 7, 8));

        InvalidOperationException exception = Assert.Throws<InvalidOperationException>(() => Validate(temporary.Path));

        Assert.Contains("records a 7x8 atlas", exception.Message, StringComparison.Ordinal);
        Assert.Contains(atlasPath, exception.Message, StringComparison.Ordinal);
    }

    /// <summary>A cooked texture the runtime parser would refuse is rejected at build time, with its path and cause.</summary>
    [Theory]
    [InlineData(4, (ushort)3, "version")]
    [InlineData(6, (ushort)1, "flags")]
    [InlineData(8, (ushort)12, "padded side")]
    [InlineData(10, (ushort)0, "used extent")]
    [InlineData(12, (ushort)64, "used extent")]
    public void RejectsACookedTextureTheRuntimeCouldNotLoad(int fieldOffset, ushort corruptValue, string fragment) {
        using TemporaryDirectory temporary = new();
        DreamcastCookedTestContent.WriteValidPackage(temporary.Path);
        byte[] cooked = CookTexture(12, 9);
        BitConverter.TryWriteBytes(cooked.AsSpan(fieldOffset), corruptValue);
        DreamcastCookedTestContent.WriteFile(temporary.Path, "textures/icon.dctex", cooked);

        InvalidOperationException exception = Assert.Throws<InvalidOperationException>(() => Validate(temporary.Path));

        Assert.Contains("textures/icon.dctex", exception.Message, StringComparison.Ordinal);
        Assert.Contains(fragment, exception.Message, StringComparison.OrdinalIgnoreCase);
    }

    /// <summary>A cooked texture whose payload length disagrees with its declared padded side is rejected.</summary>
    [Fact]
    public void RejectsACookedTextureWhoseLengthDisagreesWithItsPaddedSide() {
        using TemporaryDirectory temporary = new();
        DreamcastCookedTestContent.WriteValidPackage(temporary.Path);
        byte[] cooked = CookTexture(12, 9);
        DreamcastCookedTestContent.WriteFile(temporary.Path, "textures/icon.dctex", cooked[..^2]);

        InvalidOperationException exception = Assert.Throws<InvalidOperationException>(() => Validate(temporary.Path));

        Assert.Contains("textures/icon.dctex", exception.Message, StringComparison.Ordinal);
        Assert.Contains("ARGB4444 payload is", exception.Message, StringComparison.Ordinal);
    }

    /// <summary>A truncated cooked texture that cannot even carry a header is rejected rather than read past its end.</summary>
    [Fact]
    public void RejectsACookedTextureShorterThanItsHeader() {
        using TemporaryDirectory temporary = new();
        DreamcastCookedTestContent.WriteValidPackage(temporary.Path);
        DreamcastCookedTestContent.WriteFile(temporary.Path, "textures/icon.dctex", CookTexture(12, 9)[..8]);

        InvalidOperationException exception = Assert.Throws<InvalidOperationException>(() => Validate(temporary.Path));

        Assert.Contains("shorter than", exception.Message, StringComparison.OrdinalIgnoreCase);
    }

    /// <summary>
    /// Cooked textures are uploaded into the pool the tile accelerator leaves behind and held for the scene's
    /// lifetime, so the whole set has to fit at once. A total exactly at the limit passes: eight maximum-side
    /// textures are 8 * 512 * 512 * 2 = 4,194,304 bytes, the limit itself. Only the pixel payload counts; the
    /// sixteen-byte header is read in the builder and never uploaded.
    /// </summary>
    [Fact]
    public void AcceptsCookedTexturesExactlyAtTheVideoMemoryLimit() {
        using TemporaryDirectory temporary = new();
        DreamcastCookedTestContent.WriteValidPackage(temporary.Path);
        WriteMaximumSideTextures(temporary.Path, 8);

        Validate(temporary.Path);
    }

    /// <summary>One texture beyond that total fails the build, naming the total and the limit.</summary>
    [Fact]
    public void RejectsCookedTexturesThatCannotAllFitInVideoMemory() {
        using TemporaryDirectory temporary = new();
        DreamcastCookedTestContent.WriteValidPackage(temporary.Path);
        WriteMaximumSideTextures(temporary.Path, 9);

        InvalidOperationException exception = Assert.Throws<InvalidOperationException>(() => Validate(temporary.Path));

        Assert.Contains("video memory", exception.Message, StringComparison.OrdinalIgnoreCase);
        Assert.Contains("4718592", exception.Message, StringComparison.Ordinal);
        Assert.Contains(DreamcastTextureSchemaIds.MaximumTotalVideoMemoryBytes.ToString(), exception.Message, StringComparison.Ordinal);
    }

    /// <summary>
    /// A staged engine asset of an unsupported type is rejected with its path. The rejection applies to engine
    /// assets only; a Dreamcast cooked texture is recognized by its own magic before this branch is reached.
    /// </summary>
    [Fact]
    public void AcceptsAdditionalCookedScene() {
        using TemporaryDirectory temporary = new();
        DreamcastCookedTestContent.WriteValidPackage(temporary.Path);
        byte[] modelBytes = helengine.files.AssetSerializer.SerializeToBytes(DreamcastCookedTestContent.CreateModel(4, 2));
        byte[] materialBytes = helengine.files.AssetSerializer.SerializeToBytes(DreamcastCookedTestContent.CreateMaterial());
        DreamcastCookedTestContent.WriteFile(temporary.Path, "cooked/scenes/other.hasset", DreamcastCookedTestContent.SerializeScene(modelBytes, materialBytes, true, null));

        Validate(temporary.Path);
    }

    [Fact]
    public void AcceptsUiOnlyStartupWithLayoutAndAnimation() {
        using TemporaryDirectory temporary = new();
        SceneAsset scene = new() {
            Id = "scenes/startup.helen",
            AuthoringAssetId = "10000000000000000000000000000001",
            RootEntities = [DreamcastCookedTestContent.CreateEntity(1, true, [
                DreamcastCookedTestContent.CreateComponent(DreamcastCookedTestContent.CameraTypeId),
                DreamcastCookedTestContent.CreateComponent("helengine.LayoutComponent"),
                DreamcastCookedTestContent.CreateComponent("helengine.ScrollComponent"),
                DreamcastCookedTestContent.CreateComponent("helengine.ClipRectComponent"),
                DreamcastCookedTestContent.CreateComponent("helengine.AnimationPlayerComponent")])],
            SceneSettings = new SceneSettingsAsset()
        };
        DreamcastCookedTestContent.WriteFile(temporary.Path, DreamcastCookedTestContent.ScenePath,
            helengine.files.AssetSerializer.SerializeToBytes(scene));
        AnimationClipAsset clip = new() { Duration = 2f };
        DreamcastCookedTestContent.WriteFile(temporary.Path, "animations/menu.heanim",
            helengine.files.AssetSerializer.SerializeToBytes(clip));
        Validate(temporary.Path);
    }

    static void Validate(string root) {
        new DreamcastCookedContentValidator().Validate(root, DreamcastCookedTestContent.ScenePath);
    }

    /// <summary>Cooks a real dc-texture-v1 payload through the production cooker, so the tests pin the shipping format.</summary>
    static byte[] CookTexture(int width, int height) {
        using TextureAsset texture = DreamcastCookedTestContent.CreateTexture(width, height);
        return new DreamcastTextureCooker().Cook(texture);
    }

    static byte[] SerializeFont(string atlasPath, int width, int height) {
        using FontAsset font = new(new FontInfo("fixture", 12, 4f), null,
            new Dictionary<char, FontChar> {
                ['A'] = new(new float4(0f, 0f, 0.5f, 0.5f), 6f, 8f, 0f, 0f)
            }, 12f, width, height) {
            CookedAtlasTextureRelativePath = atlasPath
        };
        using MemoryStream stream = new();
        helengine.files.FontAssetBinarySerializer.Serialize(stream, font);
        return stream.ToArray();
    }

    /// <summary>Stages the requested number of maximum-side cooked textures, each occupying 512 * 512 * 2 video memory bytes.</summary>
    static void WriteMaximumSideTextures(string root, int count) {
        byte[] cooked = CookTexture(DreamcastTextureSchemaIds.MaximumSide, DreamcastTextureSchemaIds.MaximumSide);
        for (int index = 0; index < count; index++) {
            DreamcastCookedTestContent.WriteFile(root, $"textures/icon{index}.dctex", cooked);
        }
    }

    static void Stage(
        string root,
        ModelAsset model = null,
        PlatformMaterialAsset material = null,
        bool cameraEnabled = true,
        SceneEntityAsset[] extraEntities = null) {
        byte[] modelBytes = helengine.files.AssetSerializer.SerializeToBytes(model ?? DreamcastCookedTestContent.CreateModel(8, 12));
        byte[] materialBytes = helengine.files.AssetSerializer.SerializeToBytes(material ?? DreamcastCookedTestContent.CreateMaterial());
        DreamcastCookedTestContent.WriteFile(root, DreamcastCookedTestContent.ModelPath, modelBytes);
        DreamcastCookedTestContent.WriteFile(root, DreamcastCookedTestContent.MaterialPath, materialBytes);
        DreamcastCookedTestContent.WriteFile(root, DreamcastCookedTestContent.ScenePath, DreamcastCookedTestContent.SerializeScene(modelBytes, materialBytes, cameraEnabled, extraEntities));
    }

    sealed class TemporaryDirectory : IDisposable {
        public TemporaryDirectory() {
            Path = System.IO.Path.Combine(AppContext.BaseDirectory, "fixtures", "helengine-dc-content-" + Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(Path);
        }

        public string Path { get; }

        public void Dispose() {
            if (Directory.Exists(Path)) {
                Directory.Delete(Path, recursive: true);
            }
        }
    }
}
