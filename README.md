# Blender MCP Stella

Jalur agen AI → Blender headless, dibuat sendiri. Agen menulis/menjalankan
skrip Python `bpy`, Blender me-render tanpa layar, hasilnya frame PNG dan
video MP4. Pola yang sama dengan postingan "Antigravity + Termux" yang
beredar, tanpa membeli apa pun dari penjualnya.

## Isi

- `mcp_server.py` — server MCP (stdio, JSON-RPC 2.0), tanpa dependensi luar.
- `scripts/jet_engine.py` — contoh: mesin jet cutaway prosedural
  (kipas 22 bilah, 3 tahap kompresor, turbin emas, casing separuh terbuka,
  dudukan, dinding "HOZIN", kamera mengorbit, rotor berputar 720°/72 frame).
- `setup.sh` — pasang Blender (apt Ubuntu/Debian, atau petunjuk tarball resmi).
- `output/` — hasil render (tidak ikut repo).

## Alat MCP

| Alat | Fungsi |
|---|---|
| `blender_info` | versi + jalur biner Blender |
| `render_jet_engine` | render animasi mesin jet ke frame PNG |
| `run_blender_script` | jalankan skrip `bpy` apa pun di dalam root repo |
| `make_video` | gabung `frame_####.png` menjadi MP4 H.264 (ffmpeg) |

## Pakai

```sh
./setup.sh
python3 mcp_server.py          # agen berbicara MCP lewat stdin/stdout
```

Konfigurasi klien MCP (contoh):

```json
{
  "mcpServers": {
    "blender-stella": {
      "command": "python3",
      "args": ["/path/ke/blender-mcp-stella/mcp_server.py"]
    }
  }
}
```

Tanpa MCP pun bisa langsung:

```sh
xvfb-run -a blender -b --python scripts/jet_engine.py -- \
  --out output/frames --start 1 --end 72 --width 540 --height 960
ffmpeg -y -framerate 24 -i output/frames/frame_%04d.png \
  -c:v libx264 -pix_fmt yuv420p -crf 18 output/mesin-jet.mp4
```

## Catatan jujur

- Eevee headless butuh konteks GL: di server tanpa GPU dipakai `xvfb-run`
  + llvmpipe (perangkat lunak). Terukur di VM 1,5 core: ±5–7 detik/frame
  pada 540×960. Mesin ber-GPU jauh lebih cepat; Cycles CPU jauh lebih lambat.
- "Tanpa limit" itu klaim pemasaran. Limit agen AI tetap ada, dan render
  tetap makan waktu/CPU mesin yang menjalankan Blender.
- `run_blender_script` hanya menerima skrip di dalam root repo
  (`BLENDER_MCP_ROOT`), biner dari `BLENDER_BIN` atau PATH.
