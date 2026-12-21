# Bangun MaidDOTPatcher.exe (onefile, tanpa konsol, UI + kernel ikut terbundel)
# Jalankan dari folder MaidDOTPatcher. Hasil: dist\MaidDOTPatcher.exe
python -m PyInstaller --onefile --noconsole --name MaidDOTPatcher `
  --add-data "ui;ui" --add-data "kernels;kernels" `
  --clean --noconfirm desktop.py
Write-Host "selesai: dist\MaidDOTPatcher.exe"
