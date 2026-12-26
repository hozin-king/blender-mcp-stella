#!/usr/bin/env python3
"""Server MCP (stdio, JSON-RPC 2.0) untuk Blender headless.

Tanpa dependensi luar. Agen (Stella/Antigravity/lainnya) menjalankan:
  python3 mcp_server.py
lalu berbicara protokol MCP lewat stdin/stdout.

Alat:
  blender_info        versi Blender + jalur biner
  render_jet_engine   render animasi mesin jet prosedural
  run_blender_script  jalankan skrip bpy .py di dalam root yang diizinkan
  make_video          gabung frame PNG menjadi MP4 (ffmpeg)

Root yang diizinkan: env BLENDER_MCP_ROOT, bawaan folder repo ini.
Biner Blender: env BLENDER_BIN, bawaan `blender` di PATH.
"""
import json
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.abspath(os.environ.get(
    "BLENDER_MCP_ROOT", os.path.dirname(os.path.abspath(__file__))))
BLENDER = os.environ.get("BLENDER_BIN") or shutil.which("blender") or "blender"

TOOLS = [
    {
        "name": "blender_info",
        "description": "Versi Blender headless dan jalur binernya.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "render_jet_engine",
        "description": ("Render animasi mesin jet cutaway prosedural "
                        "(kipas berputar, kamera mengorbit) ke frame PNG."),
        "inputSchema": {
            "type": "object",
            "properties": {
                "output_dir": {"type": "string",
                               "default": "output/frames"},
                "frame_start": {"type": "integer", "default": 1},
                "frame_end": {"type": "integer", "default": 72},
                "width": {"type": "integer", "default": 540},
                "height": {"type": "integer", "default": 960},
                "engine": {"type": "string", "enum": ["eevee", "cycles"],
                           "default": "eevee"},
                "timeout_sec": {"type": "integer", "default": 1800},
            },
        },
    },
    {
        "name": "run_blender_script",
        "description": ("Jalankan skrip Python bpy di Blender headless. "
                        "Skrip harus di dalam root yang diizinkan."),
        "inputSchema": {
            "type": "object",
            "properties": {
                "script_path": {"type": "string"},
                "args": {"type": "array", "items": {"type": "string"},
                         "default": []},
                "timeout_sec": {"type": "integer", "default": 1800},
            },
            "required": ["script_path"],
        },
    },
    {
        "name": "make_video",
        "description": "Gabung frame_####.png menjadi MP4 H.264 dengan ffmpeg.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "frames_dir": {"type": "string", "default": "output/frames"},
                "output": {"type": "string",
                           "default": "output/mesin-jet.mp4"},
                "fps": {"type": "integer", "default": 24},
            },
        },
    },
]


def safe_path(path):
    full = os.path.abspath(os.path.join(ROOT, path))
    if full != ROOT and not full.startswith(ROOT + os.sep):
        raise ValueError(f"jalur di luar root yang diizinkan: {path}")
    return full


def run(cmd, timeout):
    mulai = time.time()
    proc = subprocess.run(cmd, capture_output=True, text=True,
                          timeout=timeout, cwd=ROOT)
    ekor = (proc.stdout + proc.stderr).strip().splitlines()[-25:]
    return {"exit_code": proc.returncode,
            "detik": round(time.time() - mulai, 1),
            "log_ekor": ekor}


def blender_cmd(script, args):
    cmd = [BLENDER, "-b", "--python", script, "--", *args]
    if not os.environ.get("DISPLAY") and shutil.which("xvfb-run"):
        cmd = ["xvfb-run", "-a", *cmd]  # Eevee butuh konteks GL
    return cmd


def call_tool(name, arg):
    if name == "blender_info":
        out = subprocess.run([BLENDER, "--version"], capture_output=True,
                             text=True, timeout=60)
        return {"biner": BLENDER,
                "versi": out.stdout.strip().splitlines()[:1]}
    if name == "render_jet_engine":
        out_dir = safe_path(arg.get("output_dir", "output/frames"))
        os.makedirs(out_dir, exist_ok=True)
        hasil = run(blender_cmd(
            os.path.join(ROOT, "scripts", "jet_engine.py"),
            ["--out", out_dir,
             "--start", str(arg.get("frame_start", 1)),
             "--end", str(arg.get("frame_end", 72)),
             "--width", str(arg.get("width", 540)),
             "--height", str(arg.get("height", 960)),
             "--engine", arg.get("engine", "eevee")]),
            arg.get("timeout_sec", 1800))
        hasil["frame"] = sorted(os.listdir(out_dir))
        return hasil
    if name == "run_blender_script":
        script = safe_path(arg["script_path"])
        if not script.endswith(".py") or not os.path.isfile(script):
            raise ValueError("skrip .py tidak ditemukan di root")
        return run(blender_cmd(script, [str(a) for a in arg.get("args", [])]),
                   arg.get("timeout_sec", 1800))
    if name == "make_video":
        frames = safe_path(arg.get("frames_dir", "output/frames"))
        output = safe_path(arg.get("output", "output/mesin-jet.mp4"))
        os.makedirs(os.path.dirname(output), exist_ok=True)
        hasil = run(["ffmpeg", "-y", "-framerate", str(arg.get("fps", 24)),
                     "-i", os.path.join(frames, "frame_%04d.png"),
                     "-c:v", "libx264", "-pix_fmt", "yuv420p",
                     "-crf", "18", output], 600)
        hasil["video"] = output
        hasil["ukuran_byte"] = (os.path.getsize(output)
                                if os.path.isfile(output) else 0)
        return hasil
    raise ValueError(f"alat tidak dikenal: {name}")


def balas(id_, hasil=None, error=None):
    msg = {"jsonrpc": "2.0", "id": id_}
    if error is not None:
        msg["error"] = {"code": -32000, "message": str(error)}
    else:
        msg["result"] = hasil
    sys.stdout.write(json.dumps(msg) + "\n")
    sys.stdout.flush()


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        method, id_ = req.get("method", ""), req.get("id")
        if method == "initialize":
            balas(id_, {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "blender-mcp-stella",
                               "version": "1.0.0"}})
        elif method == "notifications/initialized":
            continue
        elif method == "ping":
            balas(id_, {})
        elif method == "tools/list":
            balas(id_, {"tools": TOOLS})
        elif method == "tools/call":
            params = req.get("params", {})
            try:
                hasil = call_tool(params.get("name", ""),
                                  params.get("arguments") or {})
                balas(id_, {"content": [{
                    "type": "text",
                    "text": json.dumps(hasil, ensure_ascii=False)}],
                    "isError": hasil.get("exit_code", 0) != 0})
            except Exception as exc:  # noqa: BLE001 - laporkan ke agen
                balas(id_, {"content": [{"type": "text", "text": str(exc)}],
                            "isError": True})
        elif id_ is not None:
            balas(id_, error=f"metode tidak dikenal: {method}")


if __name__ == "__main__":
    main()
