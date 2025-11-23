$repoList = "../data/github_repositories.txt"
$destDir = "../data/cloned_repos"

if (!(Test-Path $destDir)) {
    New-Item -ItemType Directory -Force -Path $destDir | Out-Null
}

Get-Content $repoList | ForEach-Object {
    $url = $_.Trim()
    if ($url -eq "" -or $url.StartsWith("#")) { return }

    $parts = $url -split '/'
    $owner = $parts[-2]
    $repoName = $parts[-1]
    $folder = "$destDir\$owner-$repoName"

    if (Test-Path $folder) {
        Write-Host "Skipping (already cloned): $folder"
        return
    }

    Write-Host "Cloning $url -> $folder"
    git clone --depth 1 $url $folder
}
Write-Host "✅ All done! Cloned repos are in '$destDir'"
