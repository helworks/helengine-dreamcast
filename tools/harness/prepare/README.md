# Dreamcast Demo Disc inputs

Work from the Dreamcast repository in Windows PowerShell. Use a fresh private Sweet Storage lease from `storage.request_folder`, verify it with `get_lease`, and export its absolute path in `HELWORKS_SWEET_TEMP`. The managed builder uses the local NuGet cache. The Windows CLI, converter, routed menu helper and Roslyn worker come from the sibling PS1 workspace and its managed build outputs. Both CLI runs target Dreamcast.

The following commands assume the dated pair destination in `stage.py` is fresh. To keep a new pair, change that destination and the corresponding KOS input path together. Run each step only after the preceding command succeeds.

```powershell
$prep = 'tools/harness/prepare'
$project = & "$prep/new_pair.ps1"
foreach ($variant in 'A','B') {
    python -B "$prep/stage.py" $project $variant
    if ($LASTEXITCODE) { throw 'CLI staging failed' }
    python -B "$prep/retain.py" $project $variant
    if ($LASTEXITCODE) { throw 'Input verification failed' }
}
$cache = (Resolve-Path "$project/A/cache/v2/*/b/dc/Debug/debug").Path
python -B "$prep/save_profile.py" $cache
python -B "$prep/verify.py" $project
python -B "$prep/gameplay.py"
python -B "$prep/test_gameplay.py"
```

After releasing the private lease, run `python -B tools/harness/prepare/verify.py` without arguments to check the retained trees against the receipt, decode the cooked menu and validate the generated gain change.

The official CLI attempts to run the PowerShell native executor after writing the catalog. On a host without `pwsh`, only its specific launch failure at that stage is accepted. The native KOS build runs separately in `../iteration`. Keep the generated sources, project references and logs local. The input receipt records asset and source identities. It makes no claim about native execution.

The incremental API is `with gameplay.Compiler() as worker`, followed by `worker.build(index, sources)`. Supply a directory with just the two Harness C# files. Consume the four emitted C++ files before leaving the context. A new worker verifies its initial A result against the full CLI. Body edits and the unsigned CodeGain constant are supported when the generated interfaces stay compatible. Scene, asset and other module changes require fresh staging.
