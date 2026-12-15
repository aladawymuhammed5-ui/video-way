# فيديو واي — فتح المنفذ للتيم على الشبكة المحلية بس.
# لازم يتشغّل كأدمن. شوف README-UI.md.
$name = "Video Way (team) 8760"
Get-NetFirewallRule -DisplayName $name -ErrorAction SilentlyContinue |
  Remove-NetFirewallRule
New-NetFirewallRule -DisplayName $name `
  -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8760 `
  -Profile Any -RemoteAddress LocalSubnet | Out-Null
Write-Host ""
Write-Host "  tamam - port 8760 is open for the local subnet only."
Write-Host ""
Read-Host "Press Enter"
